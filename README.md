# Qwen4 · STRATA Native R4

在 **6 GB 显存的 RX 5600 XT** 上本地运行 Qwen4-35B-A3B。R4 把专家计算分配给 AMD GPU 和 AVX2 CPU，利用系统内存和 SSD 容纳显存放不下的权重。希望使用老平台的朋友也能直接试用、比较结果、报告问题。

**[下载 Windows 便携版](https://github.com/hydonequop/qwen4-strata-native-r4/releases/latest) · [模型文件](#模型下载) · [研发与实测](RESEARCH.md) · [English](#english)**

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

## 性能与限制

早期 128K 容量下的 14 次短请求覆盖工具调用、SQL、代码编辑和对话恢复等 8 组任务。Guard 与 R4 各测两轮，平均耗时由 63.39 秒降至 51.98 秒，双方均通过 7 组，中文状态排序仍失败。这个结果不能外推为通用吞吐量。约 5K token 的 OpenCode 首次预填充仍需约 42 秒。[查看原始计时、复核方法和已知问题](RESEARCH.md)。

[portable](portable) 收录便携入口、模型清单和三分片转换改动，运行请下载 Release。仓库保留 [原生增量源码](native)、[Swift CPU 实验](swift)、[早期局域网入口说明](LEGACY.md)。Swift 目前仅作研究。源码快照需要配套 R3 工程才能重新链接引擎。

## English

**Windows x64 portable build for AMD gfx1010 and AVX2.** Tested on an RX 5600 XT 6 GB, Xeon E5-2666 v3 and 32 GB RAM. Install a working AMD driver and allow 65 GiB of free SSD space before downloading. Extract the [release ZIP](https://github.com/hydonequop/qwen4-strata-native-r4/releases/latest) to a short, writable path. Put the three Q4_K_M shards and the Q4_0 MTP file from the [download list](portable/models/Download.txt) in `models`. Add the Q8_0 mmproj file for vision. Double-click **Start.cmd** and keep the console open. The first run verifies and prepares the files. Later launches reuse the cache. Keep the original files. Open http://127.0.0.1:8095/ for chat, or use model `r4-stock` at `http://127.0.0.1:8095/v1`. Localhost only by default. The 256K option is experimental.

## 致谢

基于 [Strata](https://github.com/Niko1221/Strata) 与 [PolyStrata](https://github.com/simplexai-labs/PolyStrata) 的社区改进版本。第三方版权声明见 [licenses](licenses) 和随包附带的 [组件说明](portable/licenses/COMPONENTS.txt)。权重单独获取并遵循发布方条款。
