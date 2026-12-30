# 旧版独立主机的局域网入口

本页仅供已安装早期 R4 Agent 运行目录的开发者参考。当前 Release 使用 portable 下的启动器。



已有 R4 Agent 运行目录的用户可将 R4-Agent.bat 和 r4_lan.py 放在现有 host.py 旁。仓库附 host.py 供核对。需已有匹配的 manifest.json、profile.json、experts.bin、strata.exe、模型分片、分词器、依赖库及上游 API 服务。请保留原文件的完整性校验。

1. 在 Python 3.12 环境执行 `python -m pip install -r requirements.txt`。为当前用户配置环境变量 STRATA_API_KEY，使用自己的随机密钥，至少 24 位，仅含英文字母、数字、下划线或短横线。
2. 双击 R4-Agent.bat，等待 LAN ready。默认仅限本机 `http://127.0.0.1:8095/v1`，模型名 `r4-stock`。客户端用 Bearer 密钥。按 Ctrl+C 停止。
3. 如需局域网访问，将 R4_BIND 设为本机局域网 IPv4 地址，R4_SUBNET 设为对应的私有网段，仅向该网段开放 TCP 8095。HTTP 仅适用于可信网络。后端管理端口 18098 保持本机监听。
4. 在 /v1/chat/completions 的 JSON 请求里设置 `"reasoning_effort":"low"`，可选 off、low、high、xhigh，按次生效。
