## Search split

| Configuration | Runs | Correct | Wrong | Abstained | Failed | Accuracy | Cost per run | Cost per correct answer | Median latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Exa Answer | 50 | 50 | 0 | 0 | 0 | 100% | $0.00500 | $0.00500 | 1.7 s |
| Exa search · qwen3.7-flash | 50 | 50 | 0 | 0 | 0 | 100% | $0.00804 | $0.00804 | 8.8 s |
| Perplexity Sonar (winner) | 50 | 49 | 1 | 0 | 0 | 98% | $0.00365 | $0.00373 | 2.4 s |
| Brave · qwen-flash | 50 | 44 | 6 | 0 | 0 | 88% | $0.00507 | $0.00576 | 3.4 s |
| Brave · qwen3.7-flash | 50 | 44 | 5 | 1 | 0 | 88% | $0.00592 | $0.00673 | 9.6 s |
| FRED + Financial Datasets · qwen3.7-flash | 50 | 44 | 0 | 6 | 0 | 88% | $0.01129 | $0.01283 | 11.5 s |
| Tavily advanced · qwen3.7-flash | 50 | 42 | 4 | 4 | 0 | 84% | $0.01705 | $0.02030 | 10.3 s |
| Querit · qwen3.7-flash | 50 | 38 | 4 | 8 | 0 | 76% | $0.00608 | $0.00799 | 13.1 s |
| Tavily basic · qwen3.7-flash (baseline) | 50 | 37 | 4 | 9 | 0 | 74% | $0.00920 | $0.01243 | 11.7 s |
| FRED + Financial Datasets · qwen-flash | 50 | 35 | 10 | 5 | 0 | 70% | $0.01045 | $0.01493 | 3.4 s |
| Tavily basic · qwen-flash | 50 | 34 | 10 | 6 | 0 | 68% | $0.00810 | $0.01191 | 2.8 s |
| No data · qwen3.7-flash | 50 | 10 | 8 | 32 | 0 | 20% | $0.00137 | $0.00685 | 22.2 s |
| No data · qwen-flash | 50 | 5 | 16 | 29 | 0 | 10% | $0.00002 | $0.00015 | 1.2 s |


## Held-out split

| Configuration | Runs | Correct | Wrong | Abstained | Failed | Accuracy | Cost per run | Cost per correct answer | Median latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Perplexity Sonar (winner) | 46 | 46 | 0 | 0 | 0 | 100% | $0.00364 | $0.00364 | 2.3 s |
| Exa Answer | 46 | 46 | 0 | 0 | 0 | 100% | $0.00500 | $0.00500 | 1.7 s |
| Tavily basic · qwen3.7-flash (baseline) | 46 | 28 | 6 | 12 | 0 | 61% | $0.00914 | $0.01501 | 12.8 s |
