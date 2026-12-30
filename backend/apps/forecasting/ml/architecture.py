"""Modèles de prévision.

DiffusionSTGNN : modèle principal. Il combine
  - l'historique d'une heure de chaque capteur (vitesse + indicateur de valeur manquante) ;
  - des identités apprises : capteur, créneau de 5 minutes, jour de la semaine ;
  - une convolution de diffusion bidirectionnelle sur le graphe routier (idée de DCRNN) ;
  - une matrice d'adjacence adaptative apprise (idée de Graph WaveNet).
Avec use_graph=False, on obtient l'ablation « sans graphe » : mêmes entrées, aucun échange entre capteurs.

GCNGRU : première version du projet, conservée uniquement comme point de comparaison.
"""
import numpy as np
import torch
from torch import nn

from .graph import transition


class ChannelDropout(nn.Module):
    """Dropout par canal, partagé entre capteurs : bien moins coûteux sur CPU que le dropout élémentaire."""

    def __init__(self, p):
        super().__init__()
        self.p = p

    def forward(self, h):
        if not self.training or not self.p:
            return h
        keep = 1.0 - self.p
        return h * (torch.empty(h.shape[0], 1, h.shape[2], device=h.device).bernoulli_(keep) / keep)


class DiffusionBlock(nn.Module):
    def __init__(self, dim: int, graph_dim: int, n_supports: int, order: int, dropout: float, use_graph: bool):
        super().__init__()
        self.order = order
        self.use_graph = use_graph
        if use_graph:
            self.reduce = nn.Linear(dim, graph_dim)
            self.merge = nn.Linear(graph_dim * (n_supports * order + 1), dim)
        self.norm_f = nn.LayerNorm(dim)
        self.ff = nn.Sequential(nn.Linear(dim, 2 * dim), nn.ReLU(inplace=True), nn.Linear(2 * dim, dim))
        self.drop = ChannelDropout(dropout)

    def forward(self, h, supports):
        if self.use_graph:
            z = self.reduce(h)
            parts = [z]
            for p in supports:
                q = z
                for _ in range(self.order):
                    q = torch.matmul(p, q)
                    parts.append(q)
            h = h + self.drop(torch.relu(self.merge(torch.cat(parts, -1))))
        return h + self.drop(self.ff(self.norm_f(h)))


class DiffusionSTGNN(nn.Module):
    def __init__(self, adj: np.ndarray, mean: float, std: float, hist_dim=48, emb_dim=24,
                 graph_dim=32, layers=2, order=2, dropout=0.1, use_graph=True, horizon=12, seq_len=12):
        super().__init__()
        n = adj.shape[0]
        self.config = dict(hist_dim=hist_dim, emb_dim=emb_dim, graph_dim=graph_dim, layers=layers, order=order,
                           dropout=dropout, use_graph=use_graph, horizon=horizon, seq_len=seq_len)
        dim = hist_dim + 3 * emb_dim
        self.register_buffer("mean", torch.tensor(float(mean)))
        self.register_buffer("std", torch.tensor(float(std)))
        self.register_buffer("p_fwd", torch.from_numpy(transition(adj)))
        self.register_buffer("p_bwd", torch.from_numpy(transition(adj.T.copy())))
        self.use_graph = use_graph
        self.encode = nn.Linear(2 * seq_len, hist_dim)
        self.node = nn.Parameter(torch.empty(n, emb_dim))
        self.tod = nn.Embedding(288, emb_dim)
        self.dow = nn.Embedding(7, emb_dim)
        nn.init.xavier_uniform_(self.node)
        nn.init.xavier_uniform_(self.tod.weight)
        nn.init.xavier_uniform_(self.dow.weight)
        if use_graph:
            self.src = nn.Parameter(torch.randn(n, 10))
            self.dst = nn.Parameter(torch.randn(10, n))
        self.blocks = nn.ModuleList(
            DiffusionBlock(dim, graph_dim, 3, order, dropout, use_graph) for _ in range(layers))
        self.head = nn.Linear(dim, horizon)

    def forward(self, speeds, tod, dow):
        """speeds (B, 12, N) en mph, 0 = manquant ; tod, dow (B,). Retourne (B, 12, N) en mph."""
        valid = (speeds > 0).float()
        x = (speeds - self.mean) / self.std * valid
        b, _, n = speeds.shape
        h = self.encode(torch.cat([x, valid], 1).transpose(1, 2))
        h = torch.cat([
            h,
            self.node.expand(b, -1, -1),
            self.tod(tod)[:, None].expand(-1, n, -1),
            self.dow(dow)[:, None].expand(-1, n, -1),
        ], -1)
        supports = []
        if self.use_graph:
            adaptive = torch.softmax(torch.relu(self.src @ self.dst), dim=1)
            supports = [self.p_fwd, self.p_bwd, adaptive]
        for block in self.blocks:
            h = block(h, supports)
        return self.head(h).transpose(1, 2) * self.std + self.mean


class GCNGRU(nn.Module):
    """Première version (5 époques, graphe à 1 596 liens). Entrées normalisées : (B, 12, N, 2)."""

    def __init__(self, num_nodes=207, hidden_dim=64):
        super().__init__()
        self.register_buffer("a_hat", torch.eye(num_nodes))
        self.gcn = nn.Module()
        self.gcn.linear = nn.Linear(2, hidden_dim, bias=False)
        self.gru = nn.GRU(hidden_dim, hidden_dim, batch_first=True)
        self.fc_out = nn.Linear(hidden_dim, 12)

    def forward(self, x):
        b, t, n, _ = x.shape
        h = torch.relu(self.gcn.linear(torch.einsum("nm,btmf->btnf", self.a_hat, x)))
        _, last = self.gru(h.permute(0, 2, 1, 3).reshape(b * n, t, -1))
        return self.fc_out(last[0]).view(b, n, 12).permute(0, 2, 1)
