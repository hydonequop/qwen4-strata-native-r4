# Qwen4 · STRATA Native R4 Agent

在 Windows、Xeon E5-2666 v3（AVX2）、RX 5600 XT 6 GB（gfx1010）和 32 GB RAM 上，研究本地编程 Agent 的端到端耗时。当前选用原版 Qwen4-35B-A3B Q4_K_M 配合 R4 Agent。Swift 仍是独立实验。

本仓库提供增量源码、运行入口、任务定义和脱敏数据。模型、编译产物、R3 工程、机器路径和密钥需在本地准备。下载源码即可离线复核成绩，运行推理还需要配套环境。

## 复核结果

用 Python 3.12 在仓库根目录运行 `python results/summary.py` 即可从 [请求记录](results/requests.csv) 重新汇总。14 次共同请求分为 8 组，组内每次都通过才得分。预热数学题与可选视觉题单列。耗时为共同请求耗时之和，不含加载模型。

| 版本 | 记录 | 通过组数 | 耗时 |
|---|---|---:|---:|
| Guard | desk-stock / guard-repeat | 7/8、7/8 | 63.66 / 63.12 秒 |
| 初版 Agent | agent-stock | 6/8 | 54.83 秒 |
| 固定专家放置并缓存输出头 | host-check / host-repeat | 7/8、7/8 | 52.99 / 50.97 秒 |

两次均值从 63.39 秒降到 51.98 秒，缩短约 18%。中文状态排序仍有错误。样本很小，不能由此推断普遍的准确率或其他平台的速度。记录来自 128K 容量下的短任务。256K 是新入口的配置值，未经满载验证。

- 保留动态专家路由，用 `--adapt-every 0 --adapt-swaps 0` 停止跨请求交换专家位置，减少请求顺序对结果的影响。没有默认跳过专家。
- 短请求保留输出头。主机缓存 Q8_0 输出头额外占用约 515 MiB，内存不足时回退文件读取。用 `R4_NO_HOST_HEAD=1` 可禁用。见 [实验摘要](results/comparison.json) 中的 release-check 与 host-repeat，恢复操作从 2182.8 ms 降至 121.8 ms，但 OpenCode 约 5K token 首次预填充仍需约 42.43 秒。
- [native](native) 包含历史片段草稿、验证窗口、缓存和 HIP 实验。历史草稿须经目标模型验证。实验文件存在不代表已在默认配置启用。独立历史索引检查可用 C++17 编译 native/test.cpp。构建增量引擎需设置 POLYSTRATA_ROOT，准备匹配的 diagnostics/native-r3 和 build/native-agent-20261214 编译目录及 Windows HIP 工具链，在 native 目录依次执行 `python build.py --agent` 和 `python build_head.py`。脚本依赖特定源码标记及 Ninja 对象布局，无法直接应用于任意上游版本。
- [swift](swift) 包含 RAD1 短文本 CPU 参考路径，覆盖 40 层，尚未完成整模型 AMD 加速。安装 requirements.txt 中的依赖，在 x64 MSVC 开发者命令行进入 swift，设置 SWIFT_RAD 为匹配的 RAD1 文件路径，执行 build.bat，再运行 `python swift_text.py "The capital of France is" -n 2`。

## Windows 推理入口

已有 R4 Agent 运行目录的用户可将 R4-Agent.bat 和 r4_lan.py 放在现有 host.py 旁。仓库附 host.py 供核对。需已有匹配的 manifest.json、profile.json、experts.bin、strata.exe、模型分片、分词器、依赖库及上游 API 服务。请保留原文件的完整性校验。

1. 在 Python 3.12 环境执行 `python -m pip install -r requirements.txt`。为当前用户配置环境变量 STRATA_API_KEY，使用自己的随机密钥，至少 24 位，仅含英文字母、数字、下划线或短横线。
2. 双击 R4-Agent.bat，等待 LAN ready。默认仅限本机 `http://127.0.0.1:8095/v1`，模型名 `r4-stock`。客户端用 Bearer 密钥。按 Ctrl+C 停止。
3. 如需局域网访问，将 R4_BIND 设为本机局域网 IPv4 地址，R4_SUBNET 设为对应的私有网段，仅向该网段开放 TCP 8095。HTTP 仅适用于可信网络。后端管理端口 18098 保持本机监听。
4. 在 /v1/chat/completions 的 JSON 请求里设置 `"reasoning_effort":"low"`，可选 off、low、high、xhigh，按次生效。

## 来源

引擎接口和工程基础来自 [Strata](https://github.com/Niko1221/Strata) 与 [PolyStrata](https://github.com/simplexai-labs/PolyStrata)。Swift 实验参考 [Radiance AMD](https://github.com/opengfx1030/radiance) 与 [Swift RAD1 模型](https://huggingface.co/davetha/Swift-Qwen4-35B-A3B-Radiance-IQ4R-V4-DFlash2)。第三方声明保存在 [licenses](licenses/)，模型按各自授权另行获取。
