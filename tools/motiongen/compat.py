"""Import before kimodo: PyTorch 2.16 has no torch.jit.script any more, which Kimodo puts on one function as a speed-up only."""
import torch

if not hasattr(torch.jit, 'script'):
    torch.jit.script = lambda f=None, *a, **k: f if callable(f) else (lambda g: g)
