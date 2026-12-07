"""FMCW radar signal processing, from raw ADC samples to a point cloud.

Array convention used everywhere in this package (and in matlab/+fmcw):
one frame is a complex array of shape (samples, chirp_loops, rx, tx),
the same order as the recordings store it.

The modules are listed in docs/PROJECT_PLAN.md ("Package layout") and are
added one at a time, each with tests.
"""

__version__ = "0.1.0"
