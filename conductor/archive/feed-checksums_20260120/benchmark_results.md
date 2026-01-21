# Benchmark Results: MD5 vs SHA-256

Conducted on: 2026-01-20

## Methodology
Five runs each for 1MB and 50MB files (random data), averaged.

## Results
| Size (MB) | MD5 Avg (s) | SHA-256 Avg (s) | Ratio (SHA/MD5) |
| :--- | :--- | :--- | :--- |
| 1 | 0.002106 | 0.000526 | 0.25 |
| 50 | 0.098867 | 0.026882 | 0.27 |

## Conclusion
SHA-256 is significantly faster (approx. 4x) than MD5 in this environment. 
**Decision:** Use **SHA-256** for individual feed checksums.
