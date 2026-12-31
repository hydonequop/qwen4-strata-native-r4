# Qwen4 · STRATA Native R4

在 **6 GB 显存的 RX 5600 XT** 上本地运行 Qwen4-35B-A3B。R4 把专家计算分配给 AMD GPU 和 AVX2 CPU，利用系统内存和 SSD 容纳显存放不下的权重。希望使用老平台的朋友也能直接试用、比较结果、报告问题。

**[下载 Windows 便携版](https://github.com/hydonequop/qwen4-strata-native-r4/releases/latest) · [模型文件](#模型下载) · [性能对照](#实机性能) · [复测方法](BENCHMARKS.md) · [English](#english)**

**实测平台**　Xeon E5-2666 v3 · RX 5600 XT 6 GB · 32 GB DDR3 · Windows 11

| 中文生成 | 全新代码 | 重复编辑 | 4,948 token 预填充 | 专用显存峰值 |
|---:|---:|---:|---:|---:|
| **35.9 tok/s** | **41.7 tok/s** | **57.0 tok/s** | **245.5 tok/s** | **4.69 GiB** |

用同一套三分片 Q4_K_M 权重，14 次短请求从早期 Native 的 **166.27 秒**降至 R4 的 **53.50 秒**，耗时缩短 **67.8%**。两版各跑一轮，均通过 7/8 组。旧版启动有预热告警。另一次历史对照中，R4 较 R3 节省 20.9% 时间。[查看逐项成绩和限制](#实机性能)

## 三步启动

1. 在 Release 的 **Assets** 中下载名称以 `win-x64-gfx1010.zip` 结尾的便携包。完整解压到可写的 SSD 短路径，例如 `C:\R4`。GitHub 自动生成的 Source code 压缩包只含源码。
2. 将下表中四个必需的 GGUF 文件放到解压目录的 `models` 下，保留原名。需要看图时再放入第五个文件。
3. 双击 **Start.cmd**。首次启动会核对 SHA-256，提取主干，建立专家索引、分词器和 MTP 缓存。大文件转换可能需要几分钟。保留控制台，等待浏览器打开 [本机聊天页](http://127.0.0.1:8095/)。按 Ctrl+C 停止。

| 适用范围 | 首版配置 |
|---|---|
| 实测平台 | Windows x64 · Xeon E5-2666 v3 · AVX2 · 32 GB RAM · RX 5600 XT 6 GB（gfx1010） |
| 已打包 | R4 引擎、CPU 视觉程序、内嵌 Python、HIP 与数学库、网页服务、模型转换工具 |
| 仍需准备 | 可用的 AMD 显卡驱动、下表权重。下载前建议留 65 GiB，模型就位后至少留 25 GiB 给缓存 |
| 支持边界 | 此构建针对 gfx1010。其他 GPU、纯 CPU 和 Linux 需要独立适配，尚未验证 |

## 模型下载

选用 [ggml-org 的 Qwen4-35B-A3B-GGUF](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF/tree/3491e7cd686ae33d406931faf76db98fc6cb9c06)，下方链接固定到与实测相同的版本。第 1 片主要是元数据，文件很小。第 2 片含运行时需要的 PLE 表，转换完成后请保留所有分片。不要混用同名的单文件量化。

| 用途 | 点击下载 | 大小 |
|---|---|---:|
| 必需 | [Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF/resolve/3491e7cd686ae33d406931faf76db98fc6cb9c06/Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf?download=true) | 0.011 GB |
| 必需 | [Qwen4-35B-A3B-Q4_K_M-00002-of-00003.gguf](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF/resolve/3491e7cd686ae33d406931faf76db98fc6cb9c06/Qwen4-35B-A3B-Q4_K_M-00002-of-00003.gguf?download=true) | 27.990 GB |
| 必需 | [Qwen4-35B-A3B-Q4_K_M-00003-of-00003.gguf](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF/resolve/3491e7cd686ae33d406931faf76db98fc6cb9c06/Qwen4-35B-A3B-Q4_K_M-00003-of-00003.gguf?download=true) | 4.897 GB |
| 视觉可选 | [mmproj-Qwen4-35B-A3B-Q8_0.gguf](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF/resolve/3491e7cd686ae33d406931faf76db98fc6cb9c06/mmproj-Qwen4-35B-A3B-Q8_0.gguf?download=true) | 0.614 GB |
| 必需 | [mtp-Qwen4-35B-A3B-Q4_0.gguf](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF/resolve/3491e7cd686ae33d406931faf76db98fc6cb9c06/mtp-Qwen4-35B-A3B-Q4_0.gguf?download=true) | 1.087 GB |

[全部哈希值](portable/runtime/models.json) · [纯文本下载清单](portable/models/Download.txt)

## 本机 API 与参数

默认只监听回环地址，无需密钥。请在可信电脑上运行，不要把端口转发到公网。OpenAI 兼容客户端填 `http://127.0.0.1:8095/v1` 和模型 ID `r4-stock`。如客户端强制要求 API Key，在默认本机模式下可填 `local`。若已配置 `STRATA_API_KEY`，请使用自己设置的值。

向 `/v1/chat/completions` 发送请求时，`reasoning_effort` 可逐次设为 `off`、`low`、`high` 或 `xhigh`。

```json
{"model":"r4-stock","messages":[{"role":"user","content":"请用一句话解释什么是混合专家模型。"}],"reasoning_effort":"low","max_tokens":256}
```

- 默认上下文容量 128K。环境变量 `R4_CONTEXT` 支持 32768、65536、131072、262144。256K 为实验配置，未做满载验证。实际可用长度受内存、显存与系统提交限制影响。
- 端口冲突时可修改 `R4_PORT`。设置 `R4_NO_BROWSER=1` 可关闭自动打开网页。
- 检查 `cache/engine.log` 诊断问题。转换中断或缓存损坏时，先停服务并移走 `cache` 目录，再双击重建。分享日志前请删除本机路径、对话和密钥。

## 实机性能

2026-12-30 同机对照。**Native** 是本项目早期已适配 gfx1010 的稳定版，**R4** 是 v4.0.0 发布包中的引擎。两轮共用 API 服务、Q4_0 MTP、FP16 KV、初始专家排序和 9 个 CPU 工作线程，温度为 0。上下文容量统一为 128K，最长实际输入为 4,948 token。先跑 Native，再跑 R4，各一次。下表反映两套配置在这台机器上的表现，不能代表未经修改的上游引擎或其他 GPU。

### 完成相同任务要等多久

![早期 Native 与 R4 在五组相同任务中的用时，横轴为秒，越短越快](results/latency.svg)

| 任务 | 早期 Native | R4 | 耗时变化 |
|---|---:|---:|---:|
| 14 次共同请求合计 | 166.27 s | **53.50 s** | −67.8% |
| 首段正文中位数 · 7 次流式请求 | 8.40 s | **1.95 s** | −76.7% |
| 代码改名 × 2 | 43.74 s | **16.78 s** | −61.6% |
| 两次工具调用及最终回答 | 28.91 s | **7.90 s** | −72.7% |
| 检索后切换任务，再恢复会话 | 25.46 s | **13.17 s** | −48.3% |
| SQLite × 2 | 23.91 s | **6.04 s** | −74.8% |
| 中文状态跟踪 × 2 | 16.29 s | **4.26 s** | −73.8% |
| Python 整除函数 | 9.22 s | **2.05 s** | −77.8% |
| 跨日计算 | 7.87 s | **1.39 s** | −82.4% |
| 折扣计算 · high | 10.85 s | **1.92 s** | −82.3% |

两版各自的 14 次请求合计新读 3,077 个 token。预填充累计用时 118.43 → 38.37 秒，解码累计用时 47.69 → 15.00 秒。

共同请求不含启动、热身、视觉和下方的三项追加测试。14 次合计输出 731 → 717 token，含思考。严格判分要求组内请求全部通过。两版均未通过中文状态排序。独立视觉测试中，两版都答对了四色顺序，含首次加载视觉程序在内用时 11.70 → 7.29 秒。

### 实际生成速度

| 场景 | Native tok/s | R4 tok/s | 吞吐变化 |
|---|---:|---:|---:|
| 中文解释 · 384 token | 12.1 | **35.9** | +195.5% |
| 全新 Python LRU 缓存及测试 · 768 token | 13.9 | **41.7** | +199.5% |
| 保留原代码，仅改函数名 · 2 × 220 token | 17.4 | **57.0** | +227.0% |
| SQL 查询 · 2 次 | 13.3 | **39.0** | +193.8% |

中文长答与新代码都触及长度上限，仅计吞吐，不算任务成功。改名题两版均完整返回预期代码，四次正文哈希相同。这个任务可以复制大量已有片段，不能用它估计全新代码的生成速度。多次请求的吞吐按总输出 token 除以总解码时间计算。

### 预填充和多轮复用

| 场景 | 新读 token | Native tok/s | R4 tok/s | 预填充耗时 |
|---|---:|---:|---:|---:|
| 首次代码改名 | 265 | 26.8 | **57.8** | 9.877 → 4.586 s |
| 首次工具调用 | 274 | 26.3 | **52.8** | 10.432 → 5.186 s |
| 清单检索 | 1,615 | 91.8 | **133.2** | 17.597 → 12.129 s |
| 另一份长清单检索 | 4,948 | 139.0 | **245.5** | 35.605 → 20.156 s |
| 恢复会话 | 25 | 3.9 | **46.0** | 6.457 → 0.543 s |

恢复会话时，两版都复用了 1,622 / 1,647 个输入 token，只需新读 25 个。此次完整请求从 7.163 秒变为 0.796 秒。两次清单检索均正确返回目标工单。4,948 token 的预填充吞吐提高了 76.6%。预填充时间包含该阶段的准备开销，短输入速率受固定成本影响很大。

### 6 GB 显卡和 32 GB 内存够不够

本轮两版均完成全部 19 次请求。以下为服务就绪后的采样值，主引擎工作集不含独立的 Python、视觉进程。专用显存、共享显存和工作集可能重叠，峰值也未必同时出现，请勿相加。

| 资源或启动指标 | 早期 Native | R4 |
|---|---:|---:|
| 主引擎专用显存峰值 | 4.78 GiB | **4.69 GiB** |
| 主引擎共享显存峰值 | 4.54 GiB | 3.81 GiB |
| 主引擎 RAM 工作集峰值 | 18.48 GiB | **18.63 GiB** |
| 整机最低可用物理内存 | 3.10 GiB | 3.04 GiB |
| WDDM 启动显存预算 | 4844 MiB | 4846 MiB |
| GPU 专家槽位 / RAM 驻留专家 | 123 / 16.67 GiB | 144 / 16.64 GiB |
| 已转换模型从启动到 API 就绪 | 102.78 s | 60.10 s |

Native 的锁页申请被拒，随后借助 Windows 工作集锁定专家内存，启动日志还报告一次输出头验证窗口预热失败，实际请求仍完成。R4 使用可分页专家内存。两次启动的 WDDM 预算和可用槽位不同，未清空文件缓存。请给系统和其他应用留出空间。128K 和可选 256K 表示配置容量，未验证填满后的速度和内存占用。

## 相比早期 Native 改了什么

| 优化 | 工作原理与实测 |
|---|---|
| [短输入调度](native/prompt.hpp) | 根据新读长度、已复用长度和验证窗口决定是否保留输出头。14 次共同请求中，输出头恢复从 14 次降至 1 次，累计恢复时间从 35.46 秒降至 0.13 秒。该时间已计入预填充。 |
| [主机缓存 Q8_0 输出头](native/head_cache.hpp) | 用约 515 MiB 系统内存保留匹配的权重。可用物理内存低于 2,560 MiB 时释放。历史 OpenCode 对照中，恢复步骤从 2.18 秒降到 0.12 秒，但 5,031 token 首轮预填充仍约 42.43 秒。 |
| [重复代码的片段预测](native/r4.hpp) | 在贪婪解码时用 12 token 匹配已提交的输入片段，结合 MTP 选择候选，由目标模型验证并回滚。首次改名的整条请求接受 158/164 → 186/186 个草稿 token。 |
| [固定专家放置](portable/runtime/defaults.json) | 关闭跨请求的 CPU/GPU 专家交换。模型仍逐 token 路由，所有选中专家都参与。历史测试从 6/8 恢复到 7/8，代价是不能持续换入新的热点专家。 |
| [验证窗口保护](native/window.hpp) | 在 8,192 行显存 KV 窗口内最多验证 8 行，越界时最多 3 行，限制稀疏注意力访问的页面数。保留 FP16 KV。 |
| [继承自 R3 的 CPU/GPU 内核](RESEARCH.md) | AVX2 多激活复用 Q4_K 解包，RDNA1 使用分组 GDN 和 Wave32 稀疏评分。历史三激活点积、512 行 GDN 分别快 1.18×、3.02×。这些是独立算子的速度比。 |

**已经用 R3 的用户**可参考另一组历史同题测试。14 次请求从 R3 的 64.40 秒降至 R4 正式参数的 50.97 秒，缩短 20.9%，均通过 7/8 组。该轮恢复会话反而慢了约 0.05 秒。历史数据与本轮早期 Native 对照分开统计。

[测试方法与复跑步骤](BENCHMARKS.md) · [38 条请求记录](results/paired.csv) · [内存和显存采样](results/memory.csv) · [版本与配置](results/sessions.json) · [历史实验](RESEARCH.md)

[portable](portable) 收录便携入口、模型清单和三分片转换改动，运行请下载 Release。仓库保留 [原生增量源码](native)、[Swift CPU 实验](swift)、[早期局域网入口说明](LEGACY.md)。Swift 目前仅作研究。源码快照需要配套 R3 工程才能重新链接引擎。

## English

On this PC, R4 decoded Chinese text at 35.9 tok/s, new code at 41.7 tok/s and repetitive edits at 57.0 tok/s. Prefill for a fresh 4,948-token lookup reached 245.5 tok/s. Across 14 short requests the earlier local Native build took 166.27 s and R4 took 53.50 s. One run per configuration, different WDDM budgets, no full-context stress test. [Measurements](results/paired.csv)

**Windows x64 portable build for AMD gfx1010 and AVX2.** Tested on an RX 5600 XT 6 GB, Xeon E5-2666 v3 and 32 GB RAM. Install a working AMD driver and allow 65 GiB of free SSD space before downloading. Extract the [release ZIP](https://github.com/hydonequop/qwen4-strata-native-r4/releases/latest) to a short, writable path. Put the three Q4_K_M shards and the Q4_0 MTP file from the [download list](portable/models/Download.txt) in `models`. Add the Q8_0 mmproj file for vision. Double-click **Start.cmd** and keep the console open. The first run verifies and prepares the files. Later launches reuse the cache. Keep the original files. Open http://127.0.0.1:8095/ for chat, or use model `r4-stock` at `http://127.0.0.1:8095/v1`. Localhost only by default. The 256K option is experimental.

## 致谢

基于 [Strata](https://github.com/Niko1221/Strata) 与 [PolyStrata](https://github.com/simplexai-labs/PolyStrata) 的社区改进版本。第三方版权声明见 [licenses](licenses) 和随包附带的 [组件说明](portable/licenses/COMPONENTS.txt)。权重单独获取并遵循发布方条款。
