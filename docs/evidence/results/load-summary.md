| Phase | Requests | Failed | Requests/s | Median ms | 95% ms | Max replicas (frontend / product / order) |
|---|---|---|---|---|---|---|
| 1-normal | 439 | 0 | 9.8 | 10 | 27 | 2 / 2 / 2 |
| 2-heavy-before-scaling | 3356 | 0 | 56.1 | 470 | 1100 | 2 / 2 / 2 |
| 3-heavy-while-scaling | 9648 | 0 | 64.4 | 27 | 170 | 5 / 5 / 5 |
| 4-heavy-after-scaling | 4808 | 0 | 80.3 | 35 | 200 | 5 / 5 / 5 |
