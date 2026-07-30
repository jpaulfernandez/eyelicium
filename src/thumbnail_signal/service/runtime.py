"""Process-wide safeguards for native ML runtimes used by the API service.

LightGBM and PyTorch ship different OpenMP runtimes on macOS. Allowing both
runtimes to create worker pools in one process can deadlock or segfault inside
an OpenMP barrier. These variables must therefore be set before either library
is imported.
"""

from __future__ import annotations

import os

ML_THREAD_LIMITS = {
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "VECLIB_MAXIMUM_THREADS": "1",
}

for variable, value in ML_THREAD_LIMITS.items():
    os.environ[variable] = value
