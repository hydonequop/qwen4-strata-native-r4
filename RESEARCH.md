# 研发记录与数据复核

[最新 Native 与 R4 发布版对照](BENCHMARKS.md) · [项目主页](README.md)

本页是历史实验。以下小样本保留开发阶段的试验名，使用同一批模型和 128K 配置容量。


用 Python 3.12 在仓库根目录运行 `python results/summary.py` 即可从 [请求记录](results/requests.csv) 重新汇总。14 次共同请求分为 8 组，组内每次都通过才得分。预热数学题与可选视觉题单列。耗时为共同请求耗时之和，不含加载模型。

| 版本 | 记录 | 通过组数 | 耗时 |
|---|---|---:|---:|
| Native R3 | desk-r3 | 7/8 | 64.40 秒 |
| Guard | desk-stock / guard-repeat | 7/8、7/8 | 63.66 / 63.12 秒 |
| 初版 Agent | agent-stock | 6/8 | 54.83 秒 |
| 固定专家放置 | static-agent | 7/8 | 56.30 秒 |
| 加输出头缓存，开启设备回读校验 | host-check | 7/8 | 52.99 秒 |
| 加输出头缓存，正式参数 | host-repeat | 7/8 | 50.97 秒 |

正式参数的一轮耗时 50.9666 秒，较 R3 的 64.4042 秒缩短 20.9%，较 Guard 两轮均值 63.3942 秒缩短 19.6%。此前的 51.98 秒混合了开启和关闭设备回读的两个配置，此处拆开报告。R3 共输出 735 token，R4 正式参数输出 717 token，任务用时下降包含生成长度变化。中文状态排序仍有错误。小样本结果不能推及其他平台，未填满 128K 或 256K 上下文。

| 历史比较 | R3 | R4 正式参数 | 耗时变化 |
|---|---:|---:|---:|
| 改名两次，均完整返回 220 token | 22.94 s | 16.93 s | −26.2% |
| 两次工具调用及回答 | 11.53 s | 7.57 s | −34.4% |
| 恢复旧会话，仅新增 25 token | 0.747 s | 0.795 s | +6.4% |

- 保留动态专家路由，用 `--adapt-every 0 --adapt-swaps 0` 停止跨请求交换专家位置，减少请求顺序对结果的影响。没有默认跳过专家。
- 短请求保留输出头。主机缓存 Q8_0 输出头额外占用约 515 MiB，内存不足时回退文件读取。用 `R4_NO_HOST_HEAD=1` 可禁用。见 [实验摘要](results/comparison.json) 中 Guard 的 release-check 与 R4 的 host-repeat，恢复操作从 2182.8 ms 降至 121.8 ms，但 OpenCode 约 5K token 首次预填充仍需约 42.43 秒。
- [native](native) 包含历史片段草稿、验证窗口、缓存和 HIP 实验。历史草稿须经目标模型验证。实验文件存在不代表已在默认配置启用。独立历史索引检查可用 C++17 编译 native/test.cpp。构建增量引擎需设置 POLYSTRATA_ROOT，准备匹配的 diagnostics/native-r3 和 build/native-agent-20261214 编译目录及 Windows HIP 工具链，在 native 目录依次执行 `python build.py --agent` 和 `python build_head.py`。脚本依赖特定源码标记及 Ninja 对象布局，无法直接应用于任意上游版本。
- [swift](swift) 包含 RAD1 短文本 CPU 参考路径，覆盖 40 层，尚未完成整模型 AMD 加速。安装 requirements.txt 中的依赖，在 x64 MSVC 开发者命令行进入 swift，设置 SWIFT_RAD 为匹配的 RAD1 文件路径，执行 build.bat，再运行 `python swift_text.py "The capital of France is" -n 2`。


## 从 R3 延续至 R4 的内核改进

下表来自 2026-12-15 的[独立算子实验节选](results/operators.txt)。每行比较同一算子的两条实现路径，倍率为旧用时除以新用时。不同阶段的倍率不能相乘，也不能直接当作整机吞吐提升。

| 算子与输入 | 对照 | 优化后 | 速度比 |
|---|---:|---:|---:|
| Haswell AVX2 Q4_K，双激活 | 17.027 ms | 15.699 ms | 1.08× |
| Haswell AVX2 Q4_K，三激活 | 22.309 ms | 18.929 ms | 1.18× |
| Haswell AVX2 Q4_K，混合负载 | 26.474 ms | 25.186 ms | 1.05× |
| GDN，512 行 | 1.755 ms | 0.582 ms | 3.02× |
| GDN，896 行 | 3.141 ms | 1.023 ms | 3.07× |
| QSA 评分，8,192 上下文 | 0.536 ms | 0.367 ms | 1.46× |
| QSA 评分，32,768 上下文 | 4.151 ms | 0.776 ms | 5.35× |
| QSA 评分，65,536 上下文 | 9.337 ms | 1.380 ms | 6.77× |
| QSA 评分，131,072 上下文 | 18.955 ms | 2.600 ms | 7.29× |

- **AVX2** 在同一块 Q4_K 权重上复用 scale、min 和高低半字节解包，分别累加多组激活。10 线程、101.25 MiB 权重集，表中为 7 次中位数。混合负载按 70/20/10 组合。
- **GDN** 采用两列一组的实现。表中对照为原始 variant 0 首次计时，variant 5 为优化实现。原始路径随后复测为 1.736 和 3.089 ms。比较时 FP16 输出和最终状态逐位相同，内部 FP32 临时 Y 有差异。
- **QSA** 在 gfx1010 上按 Wave32 分工。每次处理 256 条查询，仅计评分步骤，不含其他注意力计算和读盘。131,072 是独立算子的输入长度，不表示首页端到端测试实际读入了 128K。

## 来源

引擎接口和工程基础来自 [Strata](https://github.com/Niko1221/Strata) 与 [PolyStrata](https://github.com/simplexai-labs/PolyStrata)。Swift 实验参考 [Radiance AMD](https://github.com/opengfx1030/radiance) 与 [Swift RAD1 模型](https://huggingface.co/davetha/Swift-Qwen4-35B-A3B-Radiance-IQ4R-V4-DFlash2)。第三方声明保存在 [licenses](licenses/)，模型按各自授权另行获取。
