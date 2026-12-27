# 论文数字—结果文件对照表

由 `scripts/build_paper.py` 在生成论文时自动写出，不要手工改。每一行是论文正文或表格里的一个数字。
`results/paper_numbers.json` 由 `scripts/paper_numbers.py` 从各阶段的结果文件汇总；字段一栏里注明“从逐题记录加总”的，
是 `scripts/paper_numbers.py` 从 `results/full/<数据集>/rows/` 下的逐题记录加总得到的。

| # | 章节 | 数字是什么 | 论文里的写法 | 来源文件 | 字段 |
|---:|---|---|---|---|---|
| 1 | 摘要 | 准确率 | 0.688 | `results/full/medical/ga.json` | `hand_info.accuracy` |
| 2 | 摘要 | 准确率 | 0.938 | `results/full/medical/ga.json` | `best_info.accuracy` |
| 3 | 摘要 | 准确率 | 0.703 | `results/full/metaqa/ga.json` | `hand_info.accuracy` |
| 4 | 摘要 | 准确率 | 0.793 | `results/full/metaqa/ga.json` | `best_info.accuracy` |
| 5 | 摘要 | 准确率 | 0.952 | `results/full/medical/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 6 | 摘要 | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 7 | 摘要 | 准确率 | 0.780 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 8 | 摘要 | 准确率 | 0.975 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 9 | 摘要 | 平均扩展节点数 | 14.1 | `results/full/medical/baseline.json` | `systems.A*-GA.summary.avg_expanded` |
| 10 | 摘要 | 平均扩展节点数 | 5.5 | `results/full/medical/main.json` | `systems.A*-GA+LLM.summary.avg_expanded` |
| 11 | 摘要 | 平均扩展节点数 | 8.7 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.avg_expanded` |
| 12 | 摘要 | 平均扩展节点数 | 4.1 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.avg_expanded` |
| 13 | 摘要 | 准确率 | 0.419 | `results/full/medical/noise.json` | `systems.0.5.A*-GA+LLM.summary.accuracy` |
| 14 | 摘要 | 准确率 | 0.513 | `results/full/metaqa/noise.json` | `systems.0.5.A*-GA+LLM.summary.accuracy` |
| 15 | 摘要 | 准确率 | 0.919 | `results/full/medical/noise.json` | `systems.0.5.Hybrid.summary.accuracy` |
| 16 | 摘要 | 准确率 | 0.790 | `results/full/metaqa/noise.json` | `systems.0.5.Hybrid.summary.accuracy` |
| 17 | 摘要 | 准确率 | 0.975 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 18 | 摘要 | 准确率 | 0.875 | `results/full/metaqa/main.json` | `systems.Hybrid.summary.accuracy` |
| 19 | 摘要 | 真实调用总数 | 7,404 | `results/audit/all.json` | `各运行的 sources.api 之和` |
| 20 | 摘要 | 总费用（元） | 2.48 | `results/audit/all.json` | `各运行的 cost_cny.by_time_of_day 之和` |
| 21 | 二、2.4 数据集来源 | 医疗问题模板数 | 17 | `data/medical/summary.json` | `by_template 的键数` |
| 22 | 二、2.4 数据集来源 | 核对过 git blob 哈希的数据文件数 | 19 | `data/metaqa_provenance.json` | `files 里带 git_blob_sha1_in_other_repos 的条数` |
| 23 | 二、2.4 数据集来源 | 实体数 | 140 | `data/medical/summary.json` | `kg.n_entities` |
| 24 | 二、2.4 数据集来源 | 三元组数 | 339 | `data/medical/summary.json` | `kg.n_triples` |
| 25 | 二、2.4 数据集来源 | 关系数 | 10 | `data/medical/summary.json` | `kg.n_relations` |
| 26 | 二、2.4 数据集来源 | 医疗问题总数 | 139 | `data/medical/summary.json` | `n_questions` |
| 27 | 二、2.4 数据集来源 | 医疗 train 题数 | 45 | `data/medical/summary.json` | `by_split.train` |
| 28 | 二、2.4 数据集来源 | 医疗 val 题数 | 32 | `data/medical/summary.json` | `by_split.val` |
| 29 | 二、2.4 数据集来源 | 医疗 test 题数 | 62 | `data/medical/summary.json` | `by_split.test` |
| 30 | 二、2.4 数据集来源 | MetaQA 抽样题数 | 1,350 | `data/metaqa/summary.json` | `n_sampled_total` |
| 31 | 二、2.4 数据集来源 | MetaQA 每个跳数的 train 题数 | 150 | `data/metaqa/summary.json` | `sample_sizes.train` |
| 32 | 二、2.4 数据集来源 | MetaQA 每个跳数的 val 题数 | 100 | `data/metaqa/summary.json` | `sample_sizes.val` |
| 33 | 二、2.4 数据集来源 | MetaQA 每个跳数的 test 题数 | 200 | `data/metaqa/summary.json` | `sample_sizes.test` |
| 34 | 二、2.4 数据集来源 | MetaQA 三元组数 | 134,741 | `data/metaqa/summary.json` | `kb.n_triples` |
| 35 | 二、2.4 数据集来源 | MetaQA 实体数 | 43,234 | `data/metaqa/summary.json` | `kb.n_entities` |
| 36 | 二、2.4 数据集来源 | MetaQA 关系数 | 9 | `data/metaqa/summary.json` | `kb.n_relations` |
| 37 | 表1 | 实体数 | 140 | `data/medical/summary.json` | `kg.n_entities` |
| 38 | 表1 | 实体数 | 43,234 | `data/metaqa/summary.json` | `kb.n_entities` |
| 39 | 表1 | 三元组数 | 339 | `data/medical/summary.json` | `kg.n_triples` |
| 40 | 表1 | 三元组数 | 134,741 | `data/metaqa/summary.json` | `kb.n_triples` |
| 41 | 表1 | 关系数 | 10 | `data/medical/summary.json` | `kg.n_relations` |
| 42 | 表1 | 关系数 | 9 | `data/metaqa/summary.json` | `kb.n_relations` |
| 43 | 表1 | 问题数 | 139 | `data/medical/summary.json` | `n_questions` |
| 44 | 表1 | 问题数 | 1,350 | `data/metaqa/summary.json` | `n_sampled_total` |
| 45 | 表1 | 医疗 train / val / test 题数 | 45 / 32 / 62 | `data/medical/summary.json` | `by_split` |
| 46 | 表1 | MetaQA train / val / test 题数 | 450 / 300 / 600 | `data/metaqa/summary.json` | `sample_sizes × per_hop 的跳数` |
| 47 | 三、3.1 算法原理 | MCTS 迭代次数 | 100 | `results/full/medical/main.json` | `mcts_iters（顶层字段）` |
| 48 | 三、3.1 算法原理 | GA 种群规模 | 16 | `results/full/medical/ga.json` | `pop_size` |
| 49 | 三、3.1 算法原理 | GA 代数 | 20 | `results/full/medical/ga.json` | `generations` |
| 50 | 三、3.1 算法原理 | GA 随机种子 | 7 | `results/full/medical/ga.json` | `seed` |
| 51 | 三、3.2 大模型语义引导 | 服务商缓存命中占输入 token 的比例 | 52.3% | `results/audit/all.json` | `tokens.cache_hit ÷ tokens.prompt` |
| 52 | 三、3.2 大模型语义引导 | 每题请求上限 | 40 | `results/full/medical/main.json` | `cap_per_question（顶层字段）` |
| 53 | 三、3.2 大模型语义引导 | 试跑的真实调用数 | 180 | `results/audit/all.json` | `runs[trial_01].sources.api` |
| 54 | 三、3.2 大模型语义引导 | 试跑里没有回答全部候选的请求数 | 2 | `results/audit/all.json` | `runs[trial_01].parse.requests_with_fail` |
| 55 | 三、3.3 对比式检索与小样本校准 | 医疗案例数 | 1,616 | `results/full/medical/casebase.json` | `info.n_cases` |
| 56 | 三、3.3 对比式检索与小样本校准 | MetaQA 案例数 | 8,312 | `results/full/metaqa/casebase.json` | `info.n_cases` |
| 57 | 三、3.3 对比式检索与小样本校准 | 可比案例的最低相似度 | 0.85 | `results/full/medical/casebase.json` | `info.min_sim` |
| 58 | 三、3.3 对比式检索与小样本校准 | 每个候选组最多用的案例数 | 20 | `results/full/medical/casebase.json` | `info.k` |
| 59 | 三、3.3 对比式检索与小样本校准 | 最少案例数 | 2 | `results/full/medical/casebase.json` | `info.min_cases` |
| 60 | 三、3.3 对比式检索与小样本校准 | 校准问题数 | 40 | `results/full/medical/calibration.json` | `calib_n` |
| 61 | 三、3.3 对比式检索与小样本校准 | 医疗校准记录数 | 1,030 | `results/full/medical/calibration.json` | `n_records` |
| 62 | 三、3.3 对比式检索与小样本校准 | MetaQA 校准记录数 | 454 | `results/full/metaqa/calibration.json` | `n_records` |
| 63 | 四、4.1 测试环境 | 这一轮实验的费用（元） | 2.41 | `results/audit/all.json` | `cost_cny.by_time_of_day 按运行名求和，去掉试跑（trial_*）` |
| 64 | 四、4.1 测试环境 | 医疗每题扩展节点上限 | 3,000 | `results/full/medical/main.json` | `budget（顶层字段）` |
| 65 | 四、4.1 测试环境 | MetaQA 每题扩展节点上限 | 1,000 | `results/full/metaqa/main.json` | `budget（顶层字段）` |
| 66 | 四、4.1 测试环境 | GA 适应度评估的扩展节点上限 | 600 | `results/full/medical/ga.json` | `budget` |
| 67 | 四、4.1 测试环境 | 医疗测试题数 | 62 | `results/full/medical/main.json` | `n_test（顶层字段）` |
| 68 | 四、4.1 测试环境 | MetaQA 测试题数 | 600 | `results/full/metaqa/main.json` | `n_test（顶层字段）` |
| 69 | 四、4.1 测试环境 | 不接大模型的 MCTS 种子数 | 5 | `results/full/medical/baseline.json` | `mcts_seeds（顶层字段）` |
| 70 | 四、4.1 测试环境 | 接大模型的 MCTS 种子数 | 1 | `results/full/medical/main.json` | `llm_mcts_seeds（顶层字段）` |
| 71 | 四、4.1 测试环境 | 真实调用总数 | 7,404 | `results/audit/all.json` | `各运行的 sources.api 之和` |
| 72 | 四、4.1 测试环境 | 试跑的真实调用数 | 180 | `results/audit/all.json` | `runs[trial_01].sources.api` |
| 73 | 四、4.1 测试环境 | 总费用（元） | 2.48 | `results/audit/all.json` | `各运行的 cost_cny.by_time_of_day 之和` |
| 74 | 四、4.3 结果分析（GA） | 准确率 | 0.688 | `results/full/medical/ga.json` | `hand_info.accuracy` |
| 75 | 四、4.3 结果分析（GA） | hand_fitness | 63.758 | `results/full/medical/ga.json` | `hand_fitness` |
| 76 | 四、4.3 结果分析（GA） | GA 首次达到最优的代数 | 9 | `results/full/medical/ga.json` | `history 里 best 第一次等于 best_fitness 的 gen` |
| 77 | 四、4.3 结果分析（GA） | best_fitness | 91.650 | `results/full/medical/ga.json` | `best_fitness` |
| 78 | 四、4.3 结果分析（GA） | 准确率 | 0.938 | `results/full/medical/ga.json` | `best_info.accuracy` |
| 79 | 四、4.3 结果分析（GA） | 准确率 | 0.703 | `results/full/metaqa/ga.json` | `hand_info.accuracy` |
| 80 | 四、4.3 结果分析（GA） | GA 首次达到最优的代数 | 15 | `results/full/metaqa/ga.json` | `history 里 best 第一次等于 best_fitness 的 gen` |
| 81 | 四、4.3 结果分析（GA） | 准确率 | 0.793 | `results/full/metaqa/ga.json` | `best_info.accuracy` |
| 82 | 四、4.3 结果分析（GA） | MetaQA 上 GA 学到的关系重复权重 | -0.548 | `results/full/metaqa/ga.json` | `theta.repeat` |
| 83 | 四、4.3 结果分析（GA） | GA 用时（秒） | 3.3 | `results/full/medical/ga.json` | `wall_s` |
| 84 | 四、4.3 结果分析（GA） | GA 用时（秒） | 1,692 | `results/full/metaqa/ga.json` | `wall_s` |
| 85 | 四、4.3 结果分析（GA） | 准确率 | 0.952 | `results/full/medical/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 86 | 四、4.3 结果分析（GA） | 准确率 | 0.780 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 87 | 四、4.3 结果分析（GA） | 医疗上 A*-GA 比 A*-手工高的准确率 | 0.226 | `results/full/medical/baseline.json` | `systems.A*-GA.summary.accuracy − systems.A*-hand.summary.accuracy（后者在 results/full/medical/baseline.json）` |
| 88 | 四、4.3 结果分析（GA） | MetaQA 上 A*-GA 比 A*-手工高的准确率 | 0.038 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.accuracy − systems.A*-hand.summary.accuracy（后者在 results/full/metaqa/baseline.json）` |
| 89 | 四、4.3 结果分析（GA） | 平均扩展节点数 | 31.2 | `results/full/medical/baseline.json` | `systems.A*-hand.summary.avg_expanded` |
| 90 | 四、4.3 结果分析（GA） | 平均扩展节点数 | 14.1 | `results/full/medical/baseline.json` | `systems.A*-GA.summary.avg_expanded` |
| 91 | 四、4.3 结果分析（GA） | 平均扩展节点数 | 9.4 | `results/full/metaqa/baseline.json` | `systems.A*-hand.summary.avg_expanded` |
| 92 | 四、4.3 结果分析（GA） | 平均扩展节点数 | 8.7 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.avg_expanded` |
| 93 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 47.5 | `results/full/medical/baseline.json` | `systems.BFS.summary.avg_expanded` |
| 94 | 四、4.3 结果分析（主对比） | 准确率 | 0.532 | `results/full/medical/baseline.json` | `systems.BFS.summary.accuracy` |
| 95 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 270.5 | `results/full/metaqa/baseline.json` | `systems.BFS.summary.avg_expanded` |
| 96 | 四、4.3 结果分析（主对比） | 准确率 | 0.278 | `results/full/metaqa/baseline.json` | `systems.BFS.summary.accuracy` |
| 97 | 四、4.3 结果分析（主对比） | 未找到答案的题数 | 132 | `results/full/metaqa/baseline.json` | `systems.BFS.summary.not_found` |
| 98 | 四、4.3 结果分析（主对比） | 准确率 | 0.952 | `results/full/medical/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 99 | 四、4.3 结果分析（主对比） | 准确率 | 0.780 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 100 | 四、4.3 结果分析（主对比） | acc_mean | 0.835 | `results/full/medical/baseline.json` | `systems.MCTS-GA.summary.acc_mean` |
| 101 | 四、4.3 结果分析（主对比） | 准确率的种子间标准差 | 0.007 | `results/full/medical/baseline.json` | `systems.MCTS-GA.summary.acc_std` |
| 102 | 四、4.3 结果分析（主对比） | acc_mean | 0.751 | `results/full/metaqa/baseline.json` | `systems.MCTS-GA.summary.acc_mean` |
| 103 | 四、4.3 结果分析（主对比） | 准确率的种子间标准差 | 0.002 | `results/full/metaqa/baseline.json` | `systems.MCTS-GA.summary.acc_std` |
| 104 | 四、4.3 结果分析（主对比） | 医疗上 MCTS-GA 与 A*-GA 的扩展节点数之比 | 3.6 倍 | `results/full/medical/baseline.json` | `systems.MCTS-GA.summary.avg_expanded ÷ systems.A*-GA.summary.avg_expanded（后者在 results/full/medical/baseline.json）` |
| 105 | 四、4.3 结果分析（主对比） | MetaQA 上 MCTS-GA 与 A*-GA 的扩展节点数之比 | 4.5 倍 | `results/full/metaqa/baseline.json` | `systems.MCTS-GA.summary.avg_expanded ÷ systems.A*-GA.summary.avg_expanded（后者在 results/full/metaqa/baseline.json）` |
| 106 | 四、4.3 结果分析（主对比） | 准确率 | 0.952 | `results/full/medical/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 107 | 四、4.3 结果分析（主对比） | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 108 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 14.1 | `results/full/medical/baseline.json` | `systems.A*-GA.summary.avg_expanded` |
| 109 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 5.5 | `results/full/medical/main.json` | `systems.A*-GA+LLM.summary.avg_expanded` |
| 110 | 四、4.3 结果分析（主对比） | 每题请求数 | 3.73 | `results/full/medical/main.json` | `systems.A*-GA+LLM.summary.requests_per_question` |
| 111 | 四、4.3 结果分析（主对比） | 准确率 | 0.780 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 112 | 四、4.3 结果分析（主对比） | 准确率 | 0.975 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 113 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 8.7 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.avg_expanded` |
| 114 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 4.1 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.avg_expanded` |
| 115 | 四、4.3 结果分析（主对比） | 每题请求数 | 2.34 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.requests_per_question` |
| 116 | 四、4.3 结果分析（主对比） | A*-GA+LLM 在医疗上的误杀数 | 2 | `results/full/medical/rows/main__Astar-GA+LLM.jsonl` | `systems.A*-GA+LLM（逐题记录里的 judge_stats / llm_usage 加总）` |
| 117 | 四、4.3 结果分析（主对比） | A*-GA+LLM 在医疗上有大模型判断的组数 | 1,177 | `results/full/medical/rows/main__Astar-GA+LLM.jsonl` | `systems.A*-GA+LLM（逐题记录里的 judge_stats / llm_usage 加总）` |
| 118 | 四、4.3 结果分析（主对比） | A*-GA+LLM 在医疗上的误放数 | 58 | `results/full/medical/rows/main__Astar-GA+LLM.jsonl` | `systems.A*-GA+LLM（逐题记录里的 judge_stats / llm_usage 加总）` |
| 119 | 四、4.3 结果分析（主对比） | A*-GA+LLM 在医疗上有大模型判断的组数 | 1,177 | `results/full/medical/rows/main__Astar-GA+LLM.jsonl` | `systems.A*-GA+LLM（逐题记录里的 judge_stats / llm_usage 加总）` |
| 120 | 四、4.3 结果分析（主对比） | A*-GA+LLM 在 MetaQA 上的误杀数 | 14 | `results/full/metaqa/rows/main__Astar-GA+LLM.jsonl` | `systems.A*-GA+LLM（逐题记录里的 judge_stats / llm_usage 加总）` |
| 121 | 四、4.3 结果分析（主对比） | A*-GA+LLM 在 MetaQA 上有大模型判断的组数 | 6,370 | `results/full/metaqa/rows/main__Astar-GA+LLM.jsonl` | `systems.A*-GA+LLM（逐题记录里的 judge_stats / llm_usage 加总）` |
| 122 | 四、4.3 结果分析（主对比） | A*-GA+LLM 在 MetaQA 上的误放数 | 107 | `results/full/metaqa/rows/main__Astar-GA+LLM.jsonl` | `systems.A*-GA+LLM（逐题记录里的 judge_stats / llm_usage 加总）` |
| 123 | 四、4.3 结果分析（主对比） | A*-GA+LLM 在 MetaQA 上有大模型判断的组数 | 6,370 | `results/full/metaqa/rows/main__Astar-GA+LLM.jsonl` | `systems.A*-GA+LLM（逐题记录里的 judge_stats / llm_usage 加总）` |
| 124 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 7.8 | `results/full/medical/main.json` | `systems.A*-GA+LLM-soft.summary.avg_expanded` |
| 125 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 5.5 | `results/full/medical/main.json` | `systems.A*-GA+LLM.summary.avg_expanded` |
| 126 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 4.6 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM-soft.summary.avg_expanded` |
| 127 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 4.1 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.avg_expanded` |
| 128 | 四、4.3 结果分析（主对比） | A*-GA+LLM-soft 在医疗上有大模型判断的组数 | 1,447 | `results/full/medical/rows/main__Astar-GA+LLM-soft.jsonl` | `systems.A*-GA+LLM-soft（逐题记录里的 judge_stats / llm_usage 加总）` |
| 129 | 四、4.3 结果分析（主对比） | A*-GA+LLM-soft 在 MetaQA 上有大模型判断的组数 | 7,102 | `results/full/metaqa/rows/main__Astar-GA+LLM-soft.jsonl` | `systems.A*-GA+LLM-soft（逐题记录里的 judge_stats / llm_usage 加总）` |
| 130 | 四、4.3 结果分析（主对比） | 准确率 | 0.952 | `results/full/medical/main.json` | `systems.A*-GA+LLM-soft.summary.accuracy` |
| 131 | 四、4.3 结果分析（主对比） | 准确率 | 0.963 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM-soft.summary.accuracy` |
| 132 | 四、4.3 结果分析（主对比） | 准确率 | 0.780 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 133 | 四、4.3 结果分析（主对比） | acc_mean | 0.984 | `results/full/medical/main.json` | `systems.MCTS-GA+LLM.summary.acc_mean` |
| 134 | 四、4.3 结果分析（主对比） | acc_mean | 0.972 | `results/full/metaqa/main.json` | `systems.MCTS-GA+LLM.summary.acc_mean` |
| 135 | 四、4.3 结果分析（主对比） | 每题请求数 | 6.79 | `results/full/metaqa/main.json` | `systems.MCTS-GA+LLM.summary.requests_per_question` |
| 136 | 四、4.3 结果分析（主对比） | 撞到请求上限的题数 | 30 | `results/full/metaqa/rows/main__MCTS-GA+LLM.jsonl` | `systems.MCTS-GA+LLM（逐题记录里的 judge_stats / llm_usage 加总）` |
| 137 | 四、4.3 结果分析（主对比） | 医疗上 MCTS-GA+LLM 与 A*-GA+LLM 的扩展节点数之比 | 1.4 倍 | `results/full/medical/main.json` | `systems.MCTS-GA+LLM.summary.avg_expanded ÷ systems.A*-GA+LLM.summary.avg_expanded（后者在 results/full/medical/main.json）` |
| 138 | 四、4.3 结果分析（主对比） | MetaQA 上 MCTS-GA+LLM 与 A*-GA+LLM 的扩展节点数之比 | 3.9 倍 | `results/full/metaqa/main.json` | `systems.MCTS-GA+LLM.summary.avg_expanded ÷ systems.A*-GA+LLM.summary.avg_expanded（后者在 results/full/metaqa/main.json）` |
| 139 | 四、4.3 结果分析（主对比） | acc_mean | 1.000 | `results/full/medical/main.json` | `systems.MCTS-Hybrid.summary.acc_mean` |
| 140 | 四、4.3 结果分析（主对比） | acc_mean | 0.855 | `results/full/metaqa/main.json` | `systems.MCTS-Hybrid.summary.acc_mean` |
| 141 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 6.3 | `results/full/medical/main.json` | `systems.MCTS-Hybrid.summary.avg_expanded` |
| 142 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 5.0 | `results/full/medical/main.json` | `systems.Hybrid.summary.avg_expanded` |
| 143 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 14.3 | `results/full/metaqa/main.json` | `systems.MCTS-Hybrid.summary.avg_expanded` |
| 144 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 6.6 | `results/full/metaqa/main.json` | `systems.Hybrid.summary.avg_expanded` |
| 145 | 四、4.3 结果分析（主对比） | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.A*-GA+LLM+Cal.summary.accuracy` |
| 146 | 四、4.3 结果分析（主对比） | 准确率 | 0.975 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 147 | 四、4.3 结果分析（主对比） | 准确率 | 0.987 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+Cal.summary.accuracy` |
| 148 | 四、4.3 结果分析（主对比） | 大模型分数融合权重 | 0.122 | `results/full/medical/calibration.json` | `fits.40.w_llm` |
| 149 | 四、4.3 结果分析（主对比） | 检索支持度融合权重 | 0.134 | `results/full/medical/calibration.json` | `fits.40.w_ct` |
| 150 | 四、4.3 结果分析（主对比） | 大模型分数融合权重 | 0.213 | `results/full/metaqa/calibration.json` | `fits.40.w_llm` |
| 151 | 四、4.3 结果分析（主对比） | 检索支持度融合权重 | 0.183 | `results/full/metaqa/calibration.json` | `fits.40.w_ct` |
| 152 | 四、4.3 结果分析（主对比） | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.Hybrid.summary.accuracy` |
| 153 | 四、4.3 结果分析（主对比） | 平均扩展节点数 | 5.0 | `results/full/medical/main.json` | `systems.Hybrid.summary.avg_expanded` |
| 154 | 四、4.3 结果分析（主对比） | 每题请求数 | 0.92 | `results/full/medical/main.json` | `systems.Hybrid.summary.requests_per_question` |
| 155 | 四、4.3 结果分析（主对比） | Hybrid 在医疗上筛掉的候选组数 | 883 | `results/full/medical/rows/main__Hybrid.jsonl` | `systems.Hybrid（逐题记录里的 judge_stats / llm_usage 加总）` |
| 156 | 四、4.3 结果分析（主对比） | Hybrid 在医疗上筛掉的金标组数 | 2 | `results/full/medical/rows/main__Hybrid.jsonl` | `systems.Hybrid（逐题记录里的 judge_stats / llm_usage 加总）` |
| 157 | 四、4.3 结果分析（主对比） | 准确率 | 0.877 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+CT.summary.accuracy` |
| 158 | 四、4.3 结果分析（主对比） | 准确率 | 0.875 | `results/full/metaqa/main.json` | `systems.Hybrid.summary.accuracy` |
| 159 | 四、4.3 结果分析（主对比） | 未找到答案的题数 | 19 | `results/full/metaqa/main.json` | `systems.Hybrid.summary.not_found` |
| 160 | 四、4.3 结果分析（主对比） | Hybrid 在 MetaQA 上筛掉的候选组数 | 12,648 | `results/full/metaqa/rows/main__Hybrid.jsonl` | `systems.Hybrid（逐题记录里的 judge_stats / llm_usage 加总）` |
| 161 | 四、4.3 结果分析（主对比） | Hybrid 在 MetaQA 上筛掉的金标组数 | 1,207 | `results/full/metaqa/rows/main__Hybrid.jsonl` | `systems.Hybrid（逐题记录里的 judge_stats / llm_usage 加总）` |
| 162 | 四、4.3 结果分析（主对比） | A*-GA+LLM 在 1 跳题上的准确率 | 0.975 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.by_hop.1.accuracy` |
| 163 | 四、4.3 结果分析（主对比） | A*-GA+LLM+CT 在 1 跳题上的准确率 | 0.970 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+CT.summary.by_hop.1.accuracy` |
| 164 | 四、4.3 结果分析（主对比） | A*-GA+LLM 在 2 跳题上的准确率 | 1.000 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.by_hop.2.accuracy` |
| 165 | 四、4.3 结果分析（主对比） | A*-GA+LLM+CT 在 2 跳题上的准确率 | 0.995 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+CT.summary.by_hop.2.accuracy` |
| 166 | 四、4.3 结果分析（主对比） | A*-GA+LLM 在 3 跳题上的准确率 | 0.950 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.by_hop.3.accuracy` |
| 167 | 四、4.3 结果分析（主对比） | A*-GA+LLM+CT 在 3 跳题上的准确率 | 0.665 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+CT.summary.by_hop.3.accuracy` |
| 168 | 四、4.3 结果分析（主对比） | Hybrid 在 3 跳题上的准确率 | 0.660 | `results/full/metaqa/main.json` | `systems.Hybrid.summary.by_hop.3.accuracy` |
| 169 | 四、4.3 结果分析（主对比） | A*-GA+LLM+CT 在 MetaQA 上标记的疑似幻觉数 | 13 | `results/full/metaqa/rows/main__Astar-GA+LLM+CT.jsonl` | `systems.A*-GA+LLM+CT（逐题记录里的 judge_stats / llm_usage 加总）` |
| 170 | 四、4.3 结果分析（主对比） | 其中确实是金标的组数 | 2 | `results/full/metaqa/rows/main__Astar-GA+LLM+CT.jsonl` | `systems.A*-GA+LLM+CT（逐题记录里的 judge_stats / llm_usage 加总）` |
| 171 | 四、4.3 结果分析（主对比） | 每题请求数 | 2.34 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.requests_per_question` |
| 172 | 四、4.3 结果分析（主对比） | 每题请求数 | 0.51 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+CT.summary.requests_per_question` |
| 173 | 四、4.3 结果分析（主对比） | 真实调用数 | 1,402 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.llm_usage.api_calls` |
| 174 | 四、4.3 结果分析（主对比） | 真实调用数 | 256 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+CT.summary.llm_usage.api_calls` |
| 175 | 表2 | 准确率 | 0.532 | `results/full/medical/baseline.json` | `systems.BFS.summary.accuracy` |
| 176 | 表2 | 平均扩展节点数 | 47.5 | `results/full/medical/baseline.json` | `systems.BFS.summary.avg_expanded` |
| 177 | 表2 | 未找到答案的题数 | 0 | `results/full/medical/baseline.json` | `systems.BFS.summary.not_found` |
| 178 | 表2 | 准确率 | 0.278 | `results/full/metaqa/baseline.json` | `systems.BFS.summary.accuracy` |
| 179 | 表2 | 平均扩展节点数 | 270.5 | `results/full/metaqa/baseline.json` | `systems.BFS.summary.avg_expanded` |
| 180 | 表2 | 未找到答案的题数 | 132 | `results/full/metaqa/baseline.json` | `systems.BFS.summary.not_found` |
| 181 | 表2 | 准确率 | 0.726 | `results/full/medical/baseline.json` | `systems.A*-hand.summary.accuracy` |
| 182 | 表2 | 平均扩展节点数 | 31.2 | `results/full/medical/baseline.json` | `systems.A*-hand.summary.avg_expanded` |
| 183 | 表2 | 未找到答案的题数 | 0 | `results/full/medical/baseline.json` | `systems.A*-hand.summary.not_found` |
| 184 | 表2 | 准确率 | 0.742 | `results/full/metaqa/baseline.json` | `systems.A*-hand.summary.accuracy` |
| 185 | 表2 | 平均扩展节点数 | 9.4 | `results/full/metaqa/baseline.json` | `systems.A*-hand.summary.avg_expanded` |
| 186 | 表2 | 未找到答案的题数 | 0 | `results/full/metaqa/baseline.json` | `systems.A*-hand.summary.not_found` |
| 187 | 表2 | 准确率 | 0.952 | `results/full/medical/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 188 | 表2 | 平均扩展节点数 | 14.1 | `results/full/medical/baseline.json` | `systems.A*-GA.summary.avg_expanded` |
| 189 | 表2 | 未找到答案的题数 | 0 | `results/full/medical/baseline.json` | `systems.A*-GA.summary.not_found` |
| 190 | 表2 | 准确率 | 0.780 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 191 | 表2 | 平均扩展节点数 | 8.7 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.avg_expanded` |
| 192 | 表2 | 未找到答案的题数 | 0 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.not_found` |
| 193 | 表2 | acc_mean | 0.706 | `results/full/medical/baseline.json` | `systems.MCTS-hand.summary.acc_mean` |
| 194 | 表2 | 准确率的种子间标准差 | 0.013 | `results/full/medical/baseline.json` | `systems.MCTS-hand.summary.acc_std` |
| 195 | 表2 | 平均扩展节点数 | 62.4 | `results/full/medical/baseline.json` | `systems.MCTS-hand.summary.avg_expanded` |
| 196 | 表2 | 未找到答案的题数 | 0 | `results/full/medical/baseline.json` | `systems.MCTS-hand.summary.not_found` |
| 197 | 表2 | acc_mean | 0.708 | `results/full/metaqa/baseline.json` | `systems.MCTS-hand.summary.acc_mean` |
| 198 | 表2 | 准确率的种子间标准差 | 0.003 | `results/full/metaqa/baseline.json` | `systems.MCTS-hand.summary.acc_std` |
| 199 | 表2 | 平均扩展节点数 | 40.7 | `results/full/metaqa/baseline.json` | `systems.MCTS-hand.summary.avg_expanded` |
| 200 | 表2 | 未找到答案的题数 | 5 | `results/full/metaqa/baseline.json` | `systems.MCTS-hand.summary.not_found` |
| 201 | 表2 | acc_mean | 0.835 | `results/full/medical/baseline.json` | `systems.MCTS-GA.summary.acc_mean` |
| 202 | 表2 | 准确率的种子间标准差 | 0.007 | `results/full/medical/baseline.json` | `systems.MCTS-GA.summary.acc_std` |
| 203 | 表2 | 平均扩展节点数 | 50.5 | `results/full/medical/baseline.json` | `systems.MCTS-GA.summary.avg_expanded` |
| 204 | 表2 | 未找到答案的题数 | 0 | `results/full/medical/baseline.json` | `systems.MCTS-GA.summary.not_found` |
| 205 | 表2 | acc_mean | 0.751 | `results/full/metaqa/baseline.json` | `systems.MCTS-GA.summary.acc_mean` |
| 206 | 表2 | 准确率的种子间标准差 | 0.002 | `results/full/metaqa/baseline.json` | `systems.MCTS-GA.summary.acc_std` |
| 207 | 表2 | 平均扩展节点数 | 38.6 | `results/full/metaqa/baseline.json` | `systems.MCTS-GA.summary.avg_expanded` |
| 208 | 表2 | 未找到答案的题数 | 5 | `results/full/metaqa/baseline.json` | `systems.MCTS-GA.summary.not_found` |
| 209 | 表2 | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 210 | 表2 | 平均扩展节点数 | 5.5 | `results/full/medical/main.json` | `systems.A*-GA+LLM.summary.avg_expanded` |
| 211 | 表2 | 未找到答案的题数 | 0 | `results/full/medical/main.json` | `systems.A*-GA+LLM.summary.not_found` |
| 212 | 表2 | 准确率 | 0.975 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 213 | 表2 | 平均扩展节点数 | 4.1 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.avg_expanded` |
| 214 | 表2 | 未找到答案的题数 | 0 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.not_found` |
| 215 | 表2 | 准确率 | 0.952 | `results/full/medical/main.json` | `systems.A*-GA+LLM-soft.summary.accuracy` |
| 216 | 表2 | 平均扩展节点数 | 7.8 | `results/full/medical/main.json` | `systems.A*-GA+LLM-soft.summary.avg_expanded` |
| 217 | 表2 | 未找到答案的题数 | 0 | `results/full/medical/main.json` | `systems.A*-GA+LLM-soft.summary.not_found` |
| 218 | 表2 | 准确率 | 0.963 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM-soft.summary.accuracy` |
| 219 | 表2 | 平均扩展节点数 | 4.6 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM-soft.summary.avg_expanded` |
| 220 | 表2 | 未找到答案的题数 | 0 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM-soft.summary.not_found` |
| 221 | 表2 | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.A*-GA+LLM+Cal.summary.accuracy` |
| 222 | 表2 | 平均扩展节点数 | 5.6 | `results/full/medical/main.json` | `systems.A*-GA+LLM+Cal.summary.avg_expanded` |
| 223 | 表2 | 未找到答案的题数 | 0 | `results/full/medical/main.json` | `systems.A*-GA+LLM+Cal.summary.not_found` |
| 224 | 表2 | 准确率 | 0.987 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+Cal.summary.accuracy` |
| 225 | 表2 | 平均扩展节点数 | 4.3 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+Cal.summary.avg_expanded` |
| 226 | 表2 | 未找到答案的题数 | 0 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+Cal.summary.not_found` |
| 227 | 表2 | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.A*-GA+LLM+CT.summary.accuracy` |
| 228 | 表2 | 平均扩展节点数 | 5.0 | `results/full/medical/main.json` | `systems.A*-GA+LLM+CT.summary.avg_expanded` |
| 229 | 表2 | 未找到答案的题数 | 0 | `results/full/medical/main.json` | `systems.A*-GA+LLM+CT.summary.not_found` |
| 230 | 表2 | 准确率 | 0.877 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+CT.summary.accuracy` |
| 231 | 表2 | 平均扩展节点数 | 6.7 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+CT.summary.avg_expanded` |
| 232 | 表2 | 未找到答案的题数 | 19 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+CT.summary.not_found` |
| 233 | 表2 | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.Hybrid.summary.accuracy` |
| 234 | 表2 | 平均扩展节点数 | 5.0 | `results/full/medical/main.json` | `systems.Hybrid.summary.avg_expanded` |
| 235 | 表2 | 未找到答案的题数 | 0 | `results/full/medical/main.json` | `systems.Hybrid.summary.not_found` |
| 236 | 表2 | 准确率 | 0.875 | `results/full/metaqa/main.json` | `systems.Hybrid.summary.accuracy` |
| 237 | 表2 | 平均扩展节点数 | 6.6 | `results/full/metaqa/main.json` | `systems.Hybrid.summary.avg_expanded` |
| 238 | 表2 | 未找到答案的题数 | 19 | `results/full/metaqa/main.json` | `systems.Hybrid.summary.not_found` |
| 239 | 表2 | acc_mean | 0.984 | `results/full/medical/main.json` | `systems.MCTS-GA+LLM.summary.acc_mean` |
| 240 | 表2 | 平均扩展节点数 | 7.9 | `results/full/medical/main.json` | `systems.MCTS-GA+LLM.summary.avg_expanded` |
| 241 | 表2 | 未找到答案的题数 | 0 | `results/full/medical/main.json` | `systems.MCTS-GA+LLM.summary.not_found` |
| 242 | 表2 | acc_mean | 0.972 | `results/full/metaqa/main.json` | `systems.MCTS-GA+LLM.summary.acc_mean` |
| 243 | 表2 | 平均扩展节点数 | 15.8 | `results/full/metaqa/main.json` | `systems.MCTS-GA+LLM.summary.avg_expanded` |
| 244 | 表2 | 未找到答案的题数 | 0 | `results/full/metaqa/main.json` | `systems.MCTS-GA+LLM.summary.not_found` |
| 245 | 表2 | acc_mean | 1.000 | `results/full/medical/main.json` | `systems.MCTS-Hybrid.summary.acc_mean` |
| 246 | 表2 | 平均扩展节点数 | 6.3 | `results/full/medical/main.json` | `systems.MCTS-Hybrid.summary.avg_expanded` |
| 247 | 表2 | 未找到答案的题数 | 0 | `results/full/medical/main.json` | `systems.MCTS-Hybrid.summary.not_found` |
| 248 | 表2 | acc_mean | 0.855 | `results/full/metaqa/main.json` | `systems.MCTS-Hybrid.summary.acc_mean` |
| 249 | 表2 | 平均扩展节点数 | 14.3 | `results/full/metaqa/main.json` | `systems.MCTS-Hybrid.summary.avg_expanded` |
| 250 | 表2 | 未找到答案的题数 | 19 | `results/full/metaqa/main.json` | `systems.MCTS-Hybrid.summary.not_found` |
| 251 | 四、4.3 结果分析（噪声扰动） | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 252 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.887 | `results/full/medical/noise.json` | `systems.0.1.A*-GA+LLM.summary.accuracy` |
| 253 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.774 | `results/full/medical/noise.json` | `systems.0.2.A*-GA+LLM.summary.accuracy` |
| 254 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.565 | `results/full/medical/noise.json` | `systems.0.3.A*-GA+LLM.summary.accuracy` |
| 255 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.419 | `results/full/medical/noise.json` | `systems.0.5.A*-GA+LLM.summary.accuracy` |
| 256 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.975 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 257 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.837 | `results/full/metaqa/noise.json` | `systems.0.1.A*-GA+LLM.summary.accuracy` |
| 258 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.763 | `results/full/metaqa/noise.json` | `systems.0.2.A*-GA+LLM.summary.accuracy` |
| 259 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.693 | `results/full/metaqa/noise.json` | `systems.0.3.A*-GA+LLM.summary.accuracy` |
| 260 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.513 | `results/full/metaqa/noise.json` | `systems.0.5.A*-GA+LLM.summary.accuracy` |
| 261 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.903 | `results/full/medical/noise.json` | `systems.0.5.A*-GA+LLM+CT.summary.accuracy` |
| 262 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.919 | `results/full/medical/noise.json` | `systems.0.5.Hybrid.summary.accuracy` |
| 263 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.793 | `results/full/metaqa/noise.json` | `systems.0.5.A*-GA+LLM+CT.summary.accuracy` |
| 264 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.790 | `results/full/metaqa/noise.json` | `systems.0.5.Hybrid.summary.accuracy` |
| 265 | 四、4.3 结果分析（噪声扰动） | 被随机翻转的判断数 | 3,459 | `results/full/metaqa/rows/noise_p0.5__Astar-GA+LLM.jsonl` | `systems.0.5.A*-GA+LLM（逐题记录里的 judge_stats / llm_usage 加总）` |
| 266 | 四、4.3 结果分析（噪声扰动） | 被随机翻转的判断数 | 321 | `results/full/metaqa/rows/noise_p0.5__Astar-GA+LLM+CT.jsonl` | `systems.0.5.A*-GA+LLM+CT（逐题记录里的 judge_stats / llm_usage 加总）` |
| 267 | 四、4.3 结果分析（噪声扰动） | p=0.3 时 Hybrid 比 A*-GA+LLM+CT 高的准确率 | 0.016 | `results/full/medical/noise.json` | `systems.0.3.Hybrid.summary.accuracy − systems.0.3.A*-GA+LLM+CT.summary.accuracy（后者在 results/full/medical/noise.json）` |
| 268 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.984 | `results/full/medical/noise.json` | `systems.0.3.Hybrid.summary.accuracy` |
| 269 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.968 | `results/full/medical/noise.json` | `systems.0.3.A*-GA+LLM+CT.summary.accuracy` |
| 270 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.919 | `results/full/medical/noise.json` | `systems.0.5.Hybrid.summary.accuracy` |
| 271 | 四、4.3 结果分析（噪声扰动） | 准确率 | 0.903 | `results/full/medical/noise.json` | `systems.0.5.A*-GA+LLM+CT.summary.accuracy` |
| 272 | 表3 | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 273 | 表3 | 准确率 | 0.887 | `results/full/medical/noise.json` | `systems.0.1.A*-GA+LLM.summary.accuracy` |
| 274 | 表3 | 准确率 | 0.774 | `results/full/medical/noise.json` | `systems.0.2.A*-GA+LLM.summary.accuracy` |
| 275 | 表3 | 准确率 | 0.565 | `results/full/medical/noise.json` | `systems.0.3.A*-GA+LLM.summary.accuracy` |
| 276 | 表3 | 准确率 | 0.419 | `results/full/medical/noise.json` | `systems.0.5.A*-GA+LLM.summary.accuracy` |
| 277 | 表3 | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.A*-GA+LLM+CT.summary.accuracy` |
| 278 | 表3 | 准确率 | 0.984 | `results/full/medical/noise.json` | `systems.0.1.A*-GA+LLM+CT.summary.accuracy` |
| 279 | 表3 | 准确率 | 0.968 | `results/full/medical/noise.json` | `systems.0.2.A*-GA+LLM+CT.summary.accuracy` |
| 280 | 表3 | 准确率 | 0.968 | `results/full/medical/noise.json` | `systems.0.3.A*-GA+LLM+CT.summary.accuracy` |
| 281 | 表3 | 准确率 | 0.903 | `results/full/medical/noise.json` | `systems.0.5.A*-GA+LLM+CT.summary.accuracy` |
| 282 | 表3 | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.Hybrid.summary.accuracy` |
| 283 | 表3 | 准确率 | 0.984 | `results/full/medical/noise.json` | `systems.0.1.Hybrid.summary.accuracy` |
| 284 | 表3 | 准确率 | 0.968 | `results/full/medical/noise.json` | `systems.0.2.Hybrid.summary.accuracy` |
| 285 | 表3 | 准确率 | 0.984 | `results/full/medical/noise.json` | `systems.0.3.Hybrid.summary.accuracy` |
| 286 | 表3 | 准确率 | 0.919 | `results/full/medical/noise.json` | `systems.0.5.Hybrid.summary.accuracy` |
| 287 | 表3 | 准确率 | 0.975 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 288 | 表3 | 准确率 | 0.837 | `results/full/metaqa/noise.json` | `systems.0.1.A*-GA+LLM.summary.accuracy` |
| 289 | 表3 | 准确率 | 0.763 | `results/full/metaqa/noise.json` | `systems.0.2.A*-GA+LLM.summary.accuracy` |
| 290 | 表3 | 准确率 | 0.693 | `results/full/metaqa/noise.json` | `systems.0.3.A*-GA+LLM.summary.accuracy` |
| 291 | 表3 | 准确率 | 0.513 | `results/full/metaqa/noise.json` | `systems.0.5.A*-GA+LLM.summary.accuracy` |
| 292 | 表3 | 准确率 | 0.877 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+CT.summary.accuracy` |
| 293 | 表3 | 准确率 | 0.868 | `results/full/metaqa/noise.json` | `systems.0.1.A*-GA+LLM+CT.summary.accuracy` |
| 294 | 表3 | 准确率 | 0.838 | `results/full/metaqa/noise.json` | `systems.0.2.A*-GA+LLM+CT.summary.accuracy` |
| 295 | 表3 | 准确率 | 0.825 | `results/full/metaqa/noise.json` | `systems.0.3.A*-GA+LLM+CT.summary.accuracy` |
| 296 | 表3 | 准确率 | 0.793 | `results/full/metaqa/noise.json` | `systems.0.5.A*-GA+LLM+CT.summary.accuracy` |
| 297 | 表3 | 准确率 | 0.875 | `results/full/metaqa/main.json` | `systems.Hybrid.summary.accuracy` |
| 298 | 表3 | 准确率 | 0.858 | `results/full/metaqa/noise.json` | `systems.0.1.Hybrid.summary.accuracy` |
| 299 | 表3 | 准确率 | 0.833 | `results/full/metaqa/noise.json` | `systems.0.2.Hybrid.summary.accuracy` |
| 300 | 表3 | 准确率 | 0.822 | `results/full/metaqa/noise.json` | `systems.0.3.Hybrid.summary.accuracy` |
| 301 | 表3 | 准确率 | 0.790 | `results/full/metaqa/noise.json` | `systems.0.5.Hybrid.summary.accuracy` |
| 302 | 四、4.3 结果分析（标注样本量曲线） | 准确率 | 1.000 | `results/full/medical/curve.json` | `systems.5.summary.accuracy` |
| 303 | 四、4.3 结果分析（标注样本量曲线） | 准确率 | 0.875 | `results/full/metaqa/curve.json` | `systems.5.summary.accuracy` |
| 304 | 四、4.3 结果分析（标注样本量曲线） | 平均扩展节点数 | 5.0 | `results/full/medical/curve.json` | `systems.5.summary.avg_expanded` |
| 305 | 四、4.3 结果分析（标注样本量曲线） | 平均扩展节点数 | 6.4 | `results/full/metaqa/curve.json` | `systems.5.summary.avg_expanded` |
| 306 | 四、4.3 结果分析（标注样本量曲线） | 大模型分数融合权重 | 0.028 | `results/full/metaqa/calibration.json` | `fits.5.w_llm` |
| 307 | 四、4.3 结果分析（标注样本量曲线） | 大模型分数融合权重 | 0.112 | `results/full/metaqa/calibration.json` | `fits.20.w_llm` |
| 308 | 四、4.3 结果分析（留出模板实验） | 准确率 | 1.000 | `results/full/medical/heldout.json` | `systems.A*-GA+CT.normal.summary.accuracy` |
| 309 | 四、4.3 结果分析（留出模板实验） | 准确率 | 0.935 | `results/full/medical/heldout.json` | `systems.A*-GA+CT.heldout.summary.accuracy` |
| 310 | 四、4.3 结果分析（留出模板实验） | 准确率 | 0.828 | `results/full/metaqa/heldout.json` | `systems.A*-GA+CT.normal.summary.accuracy` |
| 311 | 四、4.3 结果分析（留出模板实验） | 准确率 | 0.680 | `results/full/metaqa/heldout.json` | `systems.A*-GA+CT.heldout.summary.accuracy` |
| 312 | 四、4.3 结果分析（留出模板实验） | 准确率 | 0.780 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 313 | 四、4.3 结果分析（留出模板实验） | 准确率 | 0.935 | `results/full/medical/heldout.json` | `systems.A*-GA+LLM+CT.heldout.summary.accuracy` |
| 314 | 四、4.3 结果分析（留出模板实验） | 准确率 | 0.620 | `results/full/metaqa/heldout.json` | `systems.A*-GA+LLM+CT.heldout.summary.accuracy` |
| 315 | 四、4.3 结果分析（留出模板实验） | 留出模板后找不到答案的题数 | 152 | `results/full/metaqa/heldout.json` | `systems.A*-GA+LLM+CT.heldout.summary.not_found` |
| 316 | 四、4.3 结果分析（留出模板实验） | 留出模板后被筛掉的金标组数 | 413 | `results` | `systems.A*-GA+LLM+CT.heldout（逐题记录里的 judge_stats / llm_usage 加总）` |
| 317 | 四、4.3 结果分析（接口用量） | 医疗主对比的真实调用数 | 422 | `results/full/medical/main.json` | `llm.api_calls` |
| 318 | 四、4.3 结果分析（接口用量） | 医疗噪声阶段的真实调用数 | 489 | `results/full/medical/noise.json` | `llm.api_calls` |
| 319 | 四、4.3 结果分析（接口用量） | 医疗校准记录的真实调用数 | 186 | `results/full/medical/calibration.json` | `llm.api_calls` |
| 320 | 四、4.3 结果分析（接口用量） | 医疗留出模板阶段的真实调用数 | 12 | `results/full/medical/heldout.json` | `llm.api_calls` |
| 321 | 四、4.3 结果分析（接口用量） | 医疗几个阶段的费用合计（元） | 0.37 | `results/full/medical/*.json` | `各阶段 llm.cost_by_time_cny 之和` |
| 322 | 四、4.3 结果分析（接口用量） | MetaQA 主对比的真实调用数 | 4,747 | `results/full/metaqa/main.json` | `llm.api_calls` |
| 323 | 四、4.3 结果分析（接口用量） | MetaQA 噪声阶段的真实调用数 | 989 | `results/full/metaqa/noise.json` | `llm.api_calls` |
| 324 | 四、4.3 结果分析（接口用量） | MetaQA 校准记录的真实调用数 | 57 | `results/full/metaqa/calibration.json` | `llm.api_calls` |
| 325 | 四、4.3 结果分析（接口用量） | MetaQA 留出模板阶段的真实调用数 | 322 | `results/full/metaqa/heldout.json` | `llm.api_calls` |
| 326 | 四、4.3 结果分析（接口用量） | MetaQA 几个阶段的费用合计（元） | 2.04 | `results/full/metaqa/*.json` | `各阶段 llm.cost_by_time_cny 之和` |
| 327 | 四、4.3 结果分析（接口用量） | 真实调用数 | 2,691 | `results/full/metaqa/main.json` | `systems.MCTS-GA+LLM.summary.llm_usage.api_calls` |
| 328 | 四、4.3 结果分析（接口用量） | 医疗全量实验里没有解析出判断的候选组数 | 14 | `results/audit/all.json` | `runs[full_medical_…].parse.groups − parsed` |
| 329 | 四、4.3 结果分析（接口用量） | 医疗全量实验里解析失败的请求数 | 2 | `results/audit/all.json` | `runs[full_medical_…].parse.requests_with_fail` |
| 330 | 四、4.3 结果分析（接口用量） | MetaQA 全量实验里没有解析出判断的候选组数 | 80 | `results/audit/all.json` | `runs[full_metaqa_1220-2313].parse.groups − parsed` |
| 331 | 四、4.3 结果分析（接口用量） | MetaQA 全量实验里解析失败的请求数 | 15 | `results/audit/all.json` | `runs[full_metaqa_1220-2313].parse.requests_with_fail` |
| 332 | 表4 | 医疗·校准记录 真实调用 | 186 | `results/full/medical/calibration.json` | `llm.api_calls` |
| 333 | 表4 | 医疗·校准记录 缓存答掉 | 46 | `results/full/medical/calibration.json` | `llm.cache_hits` |
| 334 | 表4 | 医疗·校准记录 输入 token | 72,669 | `results/full/medical/calibration.json` | `llm.tokens.prompt` |
| 335 | 表4 | 医疗·校准记录 输出 token | 5,620 | `results/full/medical/calibration.json` | `llm.tokens.completion` |
| 336 | 表4 | 医疗·校准记录 费用 | 0.0630 | `results/full/medical/calibration.json` | `llm.cost_by_time_cny` |
| 337 | 表4 | 医疗·主对比 真实调用 | 422 | `results/full/medical/main.json` | `llm.api_calls` |
| 338 | 表4 | 医疗·主对比 缓存答掉 | 749 | `results/full/medical/main.json` | `llm.cache_hits` |
| 339 | 表4 | 医疗·主对比 输入 token | 162,948 | `results/full/medical/main.json` | `llm.tokens.prompt` |
| 340 | 表4 | 医疗·主对比 输出 token | 12,792 | `results/full/medical/main.json` | `llm.tokens.completion` |
| 341 | 表4 | 医疗·主对比 费用 | 0.1407 | `results/full/medical/main.json` | `llm.cost_by_time_cny` |
| 342 | 表4 | 医疗·噪声 真实调用 | 489 | `results/full/medical/noise.json` | `llm.api_calls` |
| 343 | 表4 | 医疗·噪声 缓存答掉 | 1422 | `results/full/medical/noise.json` | `llm.cache_hits` |
| 344 | 表4 | 医疗·噪声 输入 token | 191,224 | `results/full/medical/noise.json` | `llm.tokens.prompt` |
| 345 | 表4 | 医疗·噪声 输出 token | 13,676 | `results/full/medical/noise.json` | `llm.tokens.completion` |
| 346 | 表4 | 医疗·噪声 费用 | 0.1633 | `results/full/medical/noise.json` | `llm.cost_by_time_cny` |
| 347 | 表4 | 医疗·曲线 真实调用 | 0 | `results/full/medical/curve.json` | `llm.api_calls` |
| 348 | 表4 | 医疗·曲线 缓存答掉 | 171 | `results/full/medical/curve.json` | `llm.cache_hits` |
| 349 | 表4 | 医疗·曲线 输入 token | 0 | `results/full/medical/curve.json` | `llm.tokens.prompt` |
| 350 | 表4 | 医疗·曲线 输出 token | 0 | `results/full/medical/curve.json` | `llm.tokens.completion` |
| 351 | 表4 | 医疗·曲线 费用 | 0.0000 | `results/full/medical/curve.json` | `llm.cost_by_time_cny` |
| 352 | 表4 | 医疗·留出模板 真实调用 | 12 | `results/full/medical/heldout.json` | `llm.api_calls` |
| 353 | 表4 | 医疗·留出模板 缓存答掉 | 384 | `results/full/medical/heldout.json` | `llm.cache_hits` |
| 354 | 表4 | 医疗·留出模板 输入 token | 4,203 | `results/full/medical/heldout.json` | `llm.tokens.prompt` |
| 355 | 表4 | 医疗·留出模板 输出 token | 218 | `results/full/medical/heldout.json` | `llm.tokens.completion` |
| 356 | 表4 | 医疗·留出模板 费用 | 0.0036 | `results/full/medical/heldout.json` | `llm.cost_by_time_cny` |
| 357 | 表4 | 医疗 真实调用合计 | 1,109 | `results/full/medical/{calibration,main,noise,curve,heldout}.json` | `llm.api_calls 五个阶段之和` |
| 358 | 表4 | 医疗 缓存答掉合计 | 2,772 | `results/full/medical/{calibration,main,noise,curve,heldout}.json` | `llm.cache_hits 五个阶段之和` |
| 359 | 表4 | 医疗 输入 token 合计 | 431,044 | `results/full/medical/{calibration,main,noise,curve,heldout}.json` | `llm.tokens.prompt 五个阶段之和` |
| 360 | 表4 | 医疗 输出 token 合计 | 32,306 | `results/full/medical/{calibration,main,noise,curve,heldout}.json` | `llm.tokens.completion 五个阶段之和` |
| 361 | 表4 | 医疗 费用合计 | 0.3706 | `results/full/medical/{calibration,main,noise,curve,heldout}.json` | `llm.cost_by_time_cny 五个阶段之和` |
| 362 | 表4 | MetaQA·校准记录 真实调用 | 57 | `results/full/metaqa/calibration.json` | `llm.api_calls` |
| 363 | 表4 | MetaQA·校准记录 缓存答掉 | 32 | `results/full/metaqa/calibration.json` | `llm.cache_hits` |
| 364 | 表4 | MetaQA·校准记录 输入 token | 23,032 | `results/full/metaqa/calibration.json` | `llm.tokens.prompt` |
| 365 | 表4 | MetaQA·校准记录 输出 token | 2,025 | `results/full/metaqa/calibration.json` | `llm.tokens.completion` |
| 366 | 表4 | MetaQA·校准记录 费用 | 0.0195 | `results/full/metaqa/calibration.json` | `llm.cost_by_time_cny` |
| 367 | 表4 | MetaQA·主对比 真实调用 | 4747 | `results/full/metaqa/main.json` | `llm.api_calls` |
| 368 | 表4 | MetaQA·主对比 缓存答掉 | 4816 | `results/full/metaqa/main.json` | `llm.cache_hits` |
| 369 | 表4 | MetaQA·主对比 输入 token | 1,948,573 | `results/full/metaqa/main.json` | `llm.tokens.prompt` |
| 370 | 表4 | MetaQA·主对比 输出 token | 171,308 | `results/full/metaqa/main.json` | `llm.tokens.completion` |
| 371 | 表4 | MetaQA·主对比 费用 | 1.5942 | `results/full/metaqa/main.json` | `llm.cost_by_time_cny` |
| 372 | 表4 | MetaQA·噪声 真实调用 | 989 | `results/full/metaqa/noise.json` | `llm.api_calls` |
| 373 | 表4 | MetaQA·噪声 缓存答掉 | 7240 | `results/full/metaqa/noise.json` | `llm.cache_hits` |
| 374 | 表4 | MetaQA·噪声 输入 token | 399,910 | `results/full/metaqa/noise.json` | `llm.tokens.prompt` |
| 375 | 表4 | MetaQA·噪声 输出 token | 32,982 | `results/full/metaqa/noise.json` | `llm.tokens.completion` |
| 376 | 表4 | MetaQA·噪声 费用 | 0.3252 | `results/full/metaqa/noise.json` | `llm.cost_by_time_cny` |
| 377 | 表4 | MetaQA·曲线 真实调用 | 0 | `results/full/metaqa/curve.json` | `llm.api_calls` |
| 378 | 表4 | MetaQA·曲线 缓存答掉 | 933 | `results/full/metaqa/curve.json` | `llm.cache_hits` |
| 379 | 表4 | MetaQA·曲线 输入 token | 0 | `results/full/metaqa/curve.json` | `llm.tokens.prompt` |
| 380 | 表4 | MetaQA·曲线 输出 token | 0 | `results/full/metaqa/curve.json` | `llm.tokens.completion` |
| 381 | 表4 | MetaQA·曲线 费用 | 0.0000 | `results/full/metaqa/curve.json` | `llm.cost_by_time_cny` |
| 382 | 表4 | MetaQA·留出模板 真实调用 | 322 | `results/full/metaqa/heldout.json` | `llm.api_calls` |
| 383 | 表4 | MetaQA·留出模板 缓存答掉 | 1154 | `results/full/metaqa/heldout.json` | `llm.cache_hits` |
| 384 | 表4 | MetaQA·留出模板 输入 token | 122,239 | `results/full/metaqa/heldout.json` | `llm.tokens.prompt` |
| 385 | 表4 | MetaQA·留出模板 输出 token | 8,584 | `results/full/metaqa/heldout.json` | `llm.tokens.completion` |
| 386 | 表4 | MetaQA·留出模板 费用 | 0.1021 | `results/full/metaqa/heldout.json` | `llm.cost_by_time_cny` |
| 387 | 表4 | MetaQA 真实调用合计 | 6,115 | `results/full/metaqa/{calibration,main,noise,curve,heldout}.json` | `llm.api_calls 五个阶段之和` |
| 388 | 表4 | MetaQA 缓存答掉合计 | 14,175 | `results/full/metaqa/{calibration,main,noise,curve,heldout}.json` | `llm.cache_hits 五个阶段之和` |
| 389 | 表4 | MetaQA 输入 token 合计 | 2,493,754 | `results/full/metaqa/{calibration,main,noise,curve,heldout}.json` | `llm.tokens.prompt 五个阶段之和` |
| 390 | 表4 | MetaQA 输出 token 合计 | 214,899 | `results/full/metaqa/{calibration,main,noise,curve,heldout}.json` | `llm.tokens.completion 五个阶段之和` |
| 391 | 表4 | MetaQA 费用合计 | 2.0410 | `results/full/metaqa/{calibration,main,noise,curve,heldout}.json` | `llm.cost_by_time_cny 五个阶段之和` |
| 392 | 表4 | 准确率 | 0.780 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 393 | 表4 | 准确率 | 0.975 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 394 | 表4 | 准确率 | 0.987 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+Cal.summary.accuracy` |
| 395 | 表4 | 平均扩展节点数 | 8.7 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.avg_expanded` |
| 396 | 表4 | 平均扩展节点数 | 4.1 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.avg_expanded` |
| 397 | 表4 | 平均扩展节点数 | 4.3 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+Cal.summary.avg_expanded` |
| 398 | 五、5.1 实践中遇到的核心问题及解决办法 | MCTS-GA+LLM 在医疗上受影响的节点占比 | 9.6% | `results/full/mcts_memo_diagnostic.json` | `datasets.medical.MCTS-GA+LLM.ratio` |
| 399 | 五、5.1 实践中遇到的核心问题及解决办法 | MCTS-Hybrid 在医疗上受影响的节点占比 | 5.7% | `results/full/mcts_memo_diagnostic.json` | `datasets.medical.MCTS-Hybrid.ratio` |
| 400 | 五、5.1 实践中遇到的核心问题及解决办法 | MCTS-GA+LLM 在 MetaQA 上受影响的节点占比 | 4.8% | `results/full/mcts_memo_diagnostic.json` | `datasets.metaqa.MCTS-GA+LLM.ratio` |
| 401 | 五、5.1 实践中遇到的核心问题及解决办法 | MCTS-Hybrid 在 MetaQA 上受影响的节点占比 | 0.7% | `results/full/mcts_memo_diagnostic.json` | `datasets.metaqa.MCTS-Hybrid.ratio` |
| 402 | 五、5.1 实践中遇到的核心问题及解决办法 | 旧实现的校准记录数 | 38,213 | `git 历史：提交 e7533b1 的 results/full/dryrun_metaqa.log` | `“记录 38213 条”（按候选边记录的旧实现，干跑）` |
| 403 | 五、5.1 实践中遇到的核心问题及解决办法 | MetaQA 校准记录数 | 454 | `results/full/metaqa/calibration.json` | `n_records` |
| 404 | 五、5.1 实践中遇到的核心问题及解决办法 | 医疗起点处支持度高于 0.8 的金标组占比 | 85.5% | `results/paper_numbers.json` | `retrieval_root_gold.medical.frac_support_gt_0.8（scripts/paper_numbers.py 在测试集起点处计算）` |
| 405 | 五、5.1 实践中遇到的核心问题及解决办法 | MetaQA 起点处支持度高于 0.8 的金标组占比 | 82.1% | `results/paper_numbers.json` | `retrieval_root_gold.metaqa.frac_support_gt_0.8（scripts/paper_numbers.py 在测试集起点处计算）` |
| 406 | 五、5.1 实践中遇到的核心问题及解决办法 | MetaQA 起点处支持度低于 0.2 的金标组占比 | 0.2% | `results/paper_numbers.json` | `retrieval_root_gold.metaqa.frac_support_lt_0.2（scripts/paper_numbers.py 在测试集起点处计算）` |
| 407 | 五、5.1 实践中遇到的核心问题及解决办法 | Hybrid 在 MetaQA 上筛掉的金标组数 | 1,207 | `results/full/metaqa/rows/main__Hybrid.jsonl` | `systems.Hybrid（逐题记录里的 judge_stats / llm_usage 加总）` |
| 408 | 五、5.1 实践中遇到的核心问题及解决办法 | 医疗干跑请求数上界 | 6,552 | `results/full/dryrun_medical.log` | `各阶段“干跑请求”之和加校准记录的 dry_run_prompts` |
| 409 | 五、5.1 实践中遇到的核心问题及解决办法 | MetaQA 干跑请求数上界 | 29,829 | `results/full/dryrun_metaqa.log` | `各阶段“干跑请求”之和加校准记录的 dry_run_prompts` |
| 410 | 五、5.1 实践中遇到的核心问题及解决办法 | 这一轮的真实调用数 | 7224 | `results/audit/all.json` | `runs 里真实调用总数减去试跑 trial_01` |
| 411 | 五、5.2 后续实验与优化方向建议 | A*-GA+LLM 在医疗上的误放率 | 4.9% | `results/full/medical/rows/main__Astar-GA+LLM.jsonl` | `systems.A*-GA+LLM（逐题记录里的 judge_stats / llm_usage 加总）` |
| 412 | 六、6.1 算法实践全程回顾 | 准确率 | 0.726 | `results/full/medical/baseline.json` | `systems.A*-hand.summary.accuracy` |
| 413 | 六、6.1 算法实践全程回顾 | 准确率 | 0.952 | `results/full/medical/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 414 | 六、6.1 算法实践全程回顾 | 准确率 | 0.742 | `results/full/metaqa/baseline.json` | `systems.A*-hand.summary.accuracy` |
| 415 | 六、6.1 算法实践全程回顾 | 准确率 | 0.780 | `results/full/metaqa/baseline.json` | `systems.A*-GA.summary.accuracy` |
| 416 | 六、6.1 算法实践全程回顾 | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 417 | 六、6.1 算法实践全程回顾 | 准确率 | 0.975 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM.summary.accuracy` |
| 418 | 六、6.1 算法实践全程回顾 | 准确率 | 0.987 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+Cal.summary.accuracy` |
| 419 | 六、6.1 算法实践全程回顾 | 准确率 | 1.000 | `results/full/medical/main.json` | `systems.Hybrid.summary.accuracy` |
| 420 | 六、6.1 算法实践全程回顾 | 准确率 | 0.877 | `results/full/metaqa/main.json` | `systems.A*-GA+LLM+CT.summary.accuracy` |
| 421 | 六、6.1 算法实践全程回顾 | 准确率 | 0.919 | `results/full/medical/noise.json` | `systems.0.5.Hybrid.summary.accuracy` |
| 422 | 六、6.1 算法实践全程回顾 | 准确率 | 0.790 | `results/full/metaqa/noise.json` | `systems.0.5.Hybrid.summary.accuracy` |
| 423 | 六、6.1 算法实践全程回顾 | 真实调用总数 | 7,404 | `results/audit/all.json` | `各运行的 sources.api 之和` |
| 424 | 六、6.1 算法实践全程回顾 | 总费用（元） | 2.48 | `results/audit/all.json` | `各运行的 cost_cny.by_time_of_day 之和` |
| 425 | 六、6.3 存在的不足与局限性 | 实体数 | 140 | `data/medical/summary.json` | `kg.n_entities` |
| 426 | 六、6.3 存在的不足与局限性 | 医疗 test 题数 | 62 | `data/medical/summary.json` | `by_split.test` |
