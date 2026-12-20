> **文档状态：历史文档（写于 2025-11-06，原 task-markdown/VPN-proxy-setting.md）** — 仅作设计/排错参考，不代表当前代码。
> 当前事实源：[交接入口](../../README.md) · [架构](../architecture.md) · [JobsDB 流程](../jobsdb-apply-pipeline.md) · [环境](../environment-and-runtime.md)
> 2026-12-20 迁移，原文未改动。

# WSL 与 Windows 共用代理的完整指南（含原理与排错）

本文面向如下典型场景：
- 你在 Windows 上运行了 VPN/代理客户端（HTTP/HTTPS 或 SOCKS5 端口一般监听在 127.0.0.1:PORT）。
- 你希望在 WSL（Ubuntu/Debian 等）里也能通过该代理访问互联网、加速包管理、让 VS Code Remote - WSL 可更新扩展等。
- 但直接在 WSL 用 127.0.0.1:PORT 不通，或者 curl 一直卡住。

本指南分三部分：核心原理、操作步骤（从零到通）、系统化排错。你可以一步步照做，也可以按目录快速定位问题。

## 0）在 WSL 里到底该“拿哪个端口”？怎么查到可用地址

- 概念澄清
  - 没有所谓“WSL 的互联网端口”。端口属于“某个进程”。在你的场景里，真正提供代理服务的是 Windows 上的代理进程（127.0.0.1:15715），WSL 只是“客户端”去连这个代理。
  - WSL 想用 Windows 的代理，有两个关键要素：
    1) Windows 宿主机在 WSL 可达的 IP（常见是 192.168.32.1）。
    2) Windows 侧对外可达的代理端口（依赖 Allow LAN 或 netsh portproxy 暴露出去的 15715）。

- 在 WSL 内获取“Windows 宿主机 IP”（推荐两种）
  ```bash
  # A. 读 resolv.conf（最通用）
  grep -m1 nameserver /etc/resolv.conf | awk '{print $2}'
  # 典型输出：192.168.32.1

  # B. 取默认网关（一般也是 Windows 宿主机）
  ip route | awk '/default/ {print $3; exit}'
  ```

- 在 WSL 内验证端口可达（HTTP 代理示例）
  ```bash
  WIN_IP=$(grep -m1 nameserver /etc/resolv.conf | awk '{print $2}')
  nc -vz $WIN_IP 15715         # 或 telnet $WIN_IP 15715
  curl -v -x http://$WIN_IP:15715 https://www.google.com -I
  ```

- 如果你的客户端只提供 SOCKS5 代理，请改用：
  ```bash
  curl -v --socks5 $WIN_IP:15715 https://www.google.com -I
  ```

- 在 Windows 侧确认监听
  ```powershell
  netstat -ano | findstr :15715
  # 理想同时看到：
  # 127.0.0.1:15715 LISTENING  <代理程序PID>
  # 192.168.32.1:15715 LISTENING <svchost/iphlpsvc 的 PID>   # 你用 portproxy 时
  ```

---

## 一、核心原理（为什么 127.0.0.1 在 WSL 里不通？）

- 127.0.0.1 是“本机环回地址”。在 Windows 与 WSL 中，彼此的 127.0.0.1 并不是同一个“本机”：
  - Windows 侧的 127.0.0.1 是 Windows 自己。
  - WSL 侧的 127.0.0.1 是 Linux 子系统自己。
- 多数 VPN/代理客户端默认只在 127.0.0.1 监听（仅本机可访问），因此 WSL 无法直接连上它。
- 解决思路有两条：
  1. 让代理客户端“对外监听”（Allow LAN / 绑定 0.0.0.0），WSL 通过宿主机 IP（常见是 192.168.32.1）访问该端口。
  2. 如果客户端不支持对外监听，用 Windows 的端口转发（netsh portproxy）把 192.168.32.1:PORT 转发到 127.0.0.1:PORT。

补充：WSL ↔ Windows 的专用虚拟交换机网卡（vEthernet WSL）通常有个地址：
- Windows 侧：192.168.32.1（示例，实际以你的 resolv.conf 中 nameserver 为准）
- WSL 侧会自动把 Windows 的这个地址写进 /etc/resolv.conf 作为 nameserver。这个地址在 WSL 内是“可达的 Windows 宿主机”。

---

## 二、最简操作路径（从零开始到打通）

下面两条路径二选一。路径A更简洁，但要求你的客户端支持“允许局域网连接”。

### 路径A：客户端支持 Allow LAN（推荐）

1. 在 VPN/代理客户端中开启：
   - 允许局域网连接（Allow LAN）
   - 或将 HTTP/HTTPS/SOCKS 代理的“监听地址/绑定地址（Bind/Listen Address）”改为 0.0.0.0
   - 端口保持原来的端口（例如 15715）

2. 在 Windows PowerShell 验证监听（建议）
   - `netstat -ano | findstr :15715`
   - 看到 0.0.0.0:15715（LISTENING）或具体网卡 IP:15715 即成功

3. 在 WSL 内测试代理
   - 从 /etc/resolv.conf 读取 Windows 宿主机 IP（nameserver 一般就是它）：
     - `cat /etc/resolv.conf` 例如得到 nameserver 192.168.32.1
   - 测试：
     - `curl -v -x http://192.168.32.1:15715 https://www.google.com -I`
   - 正常应返回 200/301/302 等响应头

4. 配置环境变量/VS Code（按需）
   - WSL 临时环境变量：
     ```bash
     export HTTP_PROXY=http://192.168.32.1:15715
     export HTTPS_PROXY=http://192.168.32.1:15715
     ```
   - VS Code（WSL 模式）settings.json：
     ```json
     {
       "http.proxy": "http://192.168.32.1:15715",
       "https.proxy": "https://192.168.32.1:15715",
       "http.proxySupport": "override",
       "http.proxyStrictSSL": false
     }
     ```

说明：
- “Internet 选项 → LAN 设置”的系统代理，不会改变你的代理进程监听地址，和 Allow LAN 不是一回事。可忽略。

---

### 路径B：客户端不支持 Allow LAN → 用 netsh 端口转发

适用：你的客户端只有“DNS/节点”类设置，没有“允许局域网连接/监听地址”，导致始终只监听 127.0.0.1。

目标：让 192.168.32.1:15715 在 Windows 上“对外”监听，并把所有流量转发到 127.0.0.1:15715（代理真实服务）。

1. 管理员 PowerShell 打开
   - 在开始菜单搜索 PowerShell → 右键“以管理员身份运行”

2. 添加端口转发
   ```powershell
   netsh interface portproxy add v4tov4 listenaddress=192.168.32.1 listenport=15715 connectaddress=127.0.0.1 connectport=15715
   ```
   - 查看规则：
     ```powershell
     netsh interface portproxy show all
     ```

3. 放行防火墙入站端口
   ```powershell
   netsh advfirewall firewall add rule name="Proxy15715" dir=in action=allow protocol=TCP localport=15715
   ```
   - 验证规则：
     ```powershell
     netsh advfirewall firewall show rule name="Proxy15715"
     ```

4. 检查监听状态
   ```powershell
   netstat -ano | findstr :15715
   ```
   - 期望同时看到：
     - TCP 127.0.0.1:15715 LISTENING（代理客户端）
     - TCP 192.168.32.1:15715 LISTENING（portproxy 监听）

5. 在 Windows 本机自测（两跳都要通）
   - 直连环回（验证代理本身）：
     ```bash
     curl -v -x http://127.0.0.1:15715 https://www.google.com -I
     ```
   - 通过转发地址（验证 portproxy + 防火墙）：
     ```bash
     curl -v -x http://192.168.32.1:15715 https://www.google.com -I
     ```

6. 在 WSL 内测试
   ```bash
   curl -v -x http://192.168.32.1:15715 https://www.google.com -I
   ```
   - 若返回 200/301/302，表示打通成功

7. 常用补充命令
   - 删除转发：
     ```powershell
     netsh interface portproxy delete v4tov4 listenaddress=192.168.32.1 listenport=15715
     ```
   - 删除防火墙规则：
     ```powershell
     netsh advfirewall firewall delete rule name="Proxy15715"
     ```

说明：
- portproxy 依赖 IP Helper 服务（iphlpsvc）。若转发异常，确保该服务已启动。
- 某些环境需开启系统 IP 路由：
  ```powershell
  reg add "HKLM\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters" /v IPEnableRouter /t REG_DWORD /d 1 /f
  ```
  - 重启生效。

---

## 三、排错清单（卡住时按顺序定位）

当你在 WSL 执行 `curl -x http://192.168.32.1:15715 https://www.google.com -I` 卡住时，通常是以下几类原因之一：

1. 代理进程本身不可用
   - 在 Windows 直接测：
     ```bash
     curl -v -x http://127.0.0.1:15715 https://www.google.com -I
     ```
   - 如果这里也卡住，说明你的 VPN/代理客户端的 HTTP 代理未工作（即使 UI 显示有端口）。重启客户端、重连节点或切换协议后再测。

2. 监听地址不对（没有对外监听）
   - 查看监听：
     ```powershell
     netstat -ano | findstr :15715
     ```
   - 只看到 127.0.0.1:15715，且你没做 portproxy → WSL 当然访问不到。
   - 解决：开启 Allow LAN 或使用路径B的 portproxy。

3. 防火墙拦截了入站连接
   - 查看规则：
     ```powershell
     netsh advfirewall firewall show rule name="Proxy15715"
     ```
   - 如果没有，添加入站放行规则；若有第三方安全软件，也需放行。

4. portproxy 规则缺失或未生效
   - 查看端口转发规则：
     ```powershell
     netsh interface portproxy show all
     ```
   - 若没有对应 v4tov4 规则，重建之。
   - 如果规则存在，但没有 192.168.32.1:15715 的 LISTENING，重启 IP Helper 服务或系统后再查。

5. 协议搞混（HTTP vs SOCKS5）
   - curl 使用 -x 默认是 HTTP 代理；如果你的客户端只有 SOCKS5 可用，HTTP 会卡住。
   - 分别测试：
     ```bash
     # HTTP 测试
     curl -v -x http://127.0.0.1:15715 https://www.google.com -I
     # SOCKS5 测试
     curl -v --socks5 127.0.0.1:15715 https://www.google.com -I
     ```
   - 如果 SOCKS 通而 HTTP 不通，可：
     - 在应用中改用 SOCKS 参数，或
     - 用 Privoxy/Polipo 在 Windows 把 SOCKS 转成本地 HTTP，再暴露到 192.168.32.1。
   - 重启 IP Service
     - 重新启动 IP Service 作为转发
      ```
      Restart-Service iphlpsvc -Force
      ```

6. 基础连通性问题（WSL 到 192.168.32.1）
   - 在 WSL：
     ```bash
     ping -c 3 192.168.32.1
     nc -vz 192.168.32.1 15715
     # 或
     telnet 192.168.32.1 15715
     ```
   - 如果 15715 连接直接失败，回到“监听/防火墙/portproxy”检查。

7. TLS/证书或特定域名问题
   - 先测试纯 HTTP：
     ```bash
     curl -v -x http://192.168.32.1:15715 http://example.com -I
     ```
   - HTTP 可通而 HTTPS 卡，可能是代理对 TLS 的处理或证书拦截引起。

8. 与系统代理设置混淆
   - “Internet 选项 → 局域网（LAN）代理”仅影响部分 WinINet 程序，不会改变代理进程监听地址。WSL 场景可以忽略这项开关。

---

## 3.1）为何偶尔会“时好时坏”，重启 iphlpsvc 又能恢复？

常见原因（经验汇总）：
- 网络栈切换/休眠/恢复/VPN 上下线后，iphlpsvc 状态异常或句柄失效，portproxy 监听不再正常工作。
- vEthernet(WSL) 的 IPv4 变更（例如 192.168.32.1 改成了别的），而你监听的是旧 IP；或 WSL 重置后 /etc/resolv.conf 指向了新的宿主机地址。
- 禁用了 IPv6（注册表或适配器层面）。即使你做的是 v4tov4，netsh portproxy 底层仍依赖 IPv6 组件，禁用会引发异常。
- 第三方防火墙/安全软件拦截或篡改防火墙策略，导致入站被丢弃。
- 代理程序本身无响应（节点故障、HTTP/SOCKS 模式不匹配），表面看像是 portproxy 问题。

快速自检步骤（按顺序）：
```powershell
# 1) 服务状况
Get-Service iphlpsvc

# 2) 监听是否存在（两条都要有）
netstat -ano | findstr :15715

# 3) 目标 IP 是否仍是 192.168.32.1（有时会变）
ipconfig | findstr /i "vEthernet WSL IPv4"

# 4) 端口连通性自测（Windows 本机）
curl -v -x http://192.168.32.1:15715 https://www.google.com -I
curl -v -x http://127.0.0.1:15715 https://www.google.com -I  # 代理本体可用性

# 5) WSL 内从客户端侧再测
#   curl/nc 成功 -> 问题多半不在网络/防火墙/portproxy
```

为什么“重启 iphlpsvc”经常有效：
- 它会重建 portproxy 的监听与内部通道，清理异常状态；类似把转发器“热插拔”一次。

建议的稳健性优化：
- 把监听建在 0.0.0.0 上，减少因 IP 变更带来的失效
  ```powershell
  netsh interface portproxy delete v4tov4 listenaddress=192.168.32.1 listenport=15715
  netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=15715 connectaddress=127.0.0.1 connectport=15715
  ```
- 确保 IPv6 绑定开启、IP Helper 开机自启；必要时对端口加明确的入站放行规则。


## 3.2）iphlpsvc 的常用操作（停/启/重启/自启/日志与分析）

- PowerShell（管理员）
  ```powershell
  # 查看状态
  Get-Service iphlpsvc

  # 重启（首选）
  Restart-Service iphlpsvc -Force

  # 若 Restart 失败，改为先停后启
  Stop-Service iphlpsvc -Force
  Start-Service iphlpsvc

  # 设为开机自启
  Set-Service iphlpsvc -StartupType Automatic

  # 确认服务细节
  sc.exe query iphlpsvc
  ```

- CMD（管理员）
  ```cmd
  net stop iphlpsvc
  net start iphlpsvc
  :: 或
  sc stop iphlpsvc
  sc start iphlpsvc
  ```

- 查看/调整适配器的 IPv6 绑定（与 portproxy 兼容性相关）
  ```powershell
  Get-NetAdapterBinding -Name "vEthernet (WSL)" -ComponentID ms_tcpip6
  Enable-NetAdapterBinding -Name "vEthernet (WSL)" -ComponentID ms_tcpip6
  ```

- 事件日志（定位异常）
  ```powershell
  # 查看最近 50 条 IP Helper 事件
  wevtutil qe Microsoft-Windows-IPHLPSVC/Operational /f:text /c:50
  ```

- 防火墙（规则检查/新建）
  ```powershell
  netsh advfirewall firewall show rule name="W2U15715"
  netsh advfirewall firewall add rule name="W2U15715" dir=in action=allow protocol=TCP localport=15715
  ```

- 监听/端口占用确认
  ```powershell
  netstat -abno | findstr :15715
  Get-NetTCPConnection -LocalPort 15715 | ft -AutoSize
  tasklist /fi "PID eq <上面 LISTENING 的 PID>"
  ```


## 3.3）一键“修复/重建”示例脚本（可保存为 .ps1 运行）

```powershell
# 以管理员 PowerShell 运行
param(
  [int]$Port = 15715,
  [string]$ConnectIP = "127.0.0.1",
  [string]$ListenIP = "0.0.0.0"   # 如需仅限 WSL 虚拟网段，可改成具体的 vEthernet(WSL) 地址
)

Write-Host "重启 IP Helper..." -ForegroundColor Cyan
try {
  Restart-Service iphlpsvc -Force -ErrorAction Stop
  Set-Service iphlpsvc -StartupType Automatic
} catch {
  Write-Warning "Restart 失败，尝试 Stop/Start..."
  Stop-Service iphlpsvc -Force -ErrorAction SilentlyContinue
  Start-Service iphlpsvc -ErrorAction Stop
}

Write-Host "重建 portproxy 规则..." -ForegroundColor Cyan
& netsh interface portproxy delete v4tov4 listenaddress=$ListenIP listenport=$Port | Out-Null
& netsh interface portproxy add v4tov4 listenaddress=$ListenIP listenport=$Port connectaddress=$ConnectIP connectport=$Port | Out-Null

Write-Host "同步防火墙规则..." -ForegroundColor Cyan
& netsh advfirewall firewall delete rule name="Proxy$Port" | Out-Null
& netsh advfirewall firewall add rule name="Proxy$Port" dir=in action=allow protocol=TCP localport=$Port | Out-Null

Write-Host "当前监听：" -ForegroundColor Green
& netstat -ano | findstr ":$Port"

Write-Host "完成。请从 WSL 执行：curl -v -x http://<WIN_IP>:$Port https://www.google.com -I" -ForegroundColor Yellow
```

使用提示：
- 若你只使用 HTTP 代理端口，把上面 $Port 改成你的端口即可；
- 若代理是 SOCKS5，请在 WSL 用 curl 的 --socks5 方式测试；
- 若 vEthernet(WSL) 的 IP 会频繁变化，保持 ListenIP 为 0.0.0.0 更稳妥；如果你只想暴露给 WSL，不想暴露到其他网卡，可以把防火墙规则的作用域限制到 WSL 网段（高级防火墙里可配置“远程 IP”范围）。


## 四、常见应用配置示例

- WSL shell（临时）
  ```bash
  export HTTP_PROXY=http://192.168.32.1:15715
  export HTTPS_PROXY=http://192.168.32.1:15715
  ```

- WSL shell（永久：bash）
  ```bash
  echo 'export HTTP_PROXY=http://192.168.32.1:15715' >> ~/.bashrc
  echo 'export HTTPS_PROXY=http://192.168.32.1:15715' >> ~/.bashrc
  source ~/.bashrc
  ```

- Git（在 WSL）
  ```bash
  git config --global http.proxy http://192.168.32.1:15715
  git config --global https.proxy http://192.168.32.1:15715
  ```
  - 取消：
    ```bash
    git config --global --unset http.proxy
    git config --global --unset https.proxy
    ```

- VS Code（WSL 侧 settings.json）
  ```json
  {
    "http.proxy": "http://192.168.32.1:15715",
    "https.proxy": "https://192.168.32.1:15715",
    "http.proxySupport": "override",
    "http.proxyStrictSSL": false
  }
  ```

---

## 五、FAQ

- **Q：为什么我把“Internet 选项 → LAN 代理”勾上了，WSL 仍不通？**  
  A：它不改变代理进程的监听地址。WSL 能否访问，取决于你的代理端口是否在 0.0.0.0/192.168.32.1 上监听，或是否设置了 portproxy。

- **Q：nameserver 192.168.32.1 有什么用？**  
  A：这是 Windows 宿主机在 WSL 虚拟交换机上的地址。WSL 通过它访问 Windows（包括你的代理端口）。

- **Q：安全性如何？**  
  A：Allow LAN/portproxy 会在本机某 IP 开放监听端口。若在不可信网络，建议：
  - 仅在 vEthernet(WSL) 地址上监听（192.168.32.1），避免在 WLAN/以太网公网地址监听；
  - Windows 防火墙限制作用域，仅允许来自本地子网/WSL 子网的访问；
  - 用完后删除规则。

- **Q：我看到 curl 卡住，但不是端口问题？**  
  A：加 `-v` 观察卡在“CONNECT”还是“TLS 握手”。若 CONNECT 已 200 OK 而 TLS 卡住，换节点或检查代理的证书拦截/过滤。

---

## 六、你可以保存的“速查卡”

- 查宿主机 IP（WSL 内）：
  ```bash
  grep -m1 nameserver /etc/resolv.conf
  ```
- Windows 侧检测代理可用：
  ```bash
  curl -v -x http://127.0.0.1:PORT https://www.google.com -I
  ```
- WSL 侧测试代理：
  ```bash
  curl -v -x http://WIN_IP:PORT https://www.google.com -I
  ```
- 检查监听（Windows）：
  ```powershell
  netstat -ano | findstr :PORT
  ```
- 添加 portproxy（管理员 PowerShell）：
  ```powershell
  netsh interface portproxy add v4tov4 listenaddress=WIN_IP listenport=PORT connectaddress=127.0.0.1 connectport=PORT
  ```
- 放行防火墙（管理员 PowerShell）：
  ```powershell
  netsh advfirewall firewall add rule name="ProxyPORT" dir=in action=allow protocol=TCP localport=PORT
  ```

示例端口代入：`PORT=15715`，`WIN_IP=192.168.32.1`。

---

如果你愿意，我可以继续写“进阶篇”：  
- 用 SOCKS5 代理时如何在 Linux/WSL 里配置（curl、git、apt、npm、pip 等）。  
- 用 Privoxy 将 SOCKS 转 HTTP 的完整步骤。  
- 如何仅对特定域名/命令启用代理，避免全局代理副作用。  
- Windows 防火墙把端口监听限定在 vEthernet(WSL) 上的做法。  
- 在企业网络/代理链场景下的分层排错思路。

## 2）portproxy 的方向到底怎么理解？请求/响应是怎么走的

- 你创建的规则：
  - listenaddress=192.168.32.1 listenport=15715
  - connectaddress=127.0.0.1 connectport=15715
- 意思是：Windows 的 IP Helper（iphlpsvc）在 192.168.32.1:15715 上“代收”连接，然后在本机再发起一条到 127.0.0.1:15715 的连接，把两端的 TCP 字节流做双向转发。

- 数据流（双向、对称，不是“只转请求不转响应”）
  ```
  WSL(172.28.x.x) --TCP--> 192.168.32.1:15715  [Windows: iphlpsvc/portproxy监听]
                                   ||
                                   || 端内转接（开第二条环回连接）
                                   VV
                         127.0.0.1:15715 [Windows: 代理程序]
                                   ||
                            <— 外网服务器 —>
  ```
  - 从 WSL 发出的“请求数据”会被转到 127.0.0.1:15715；
  - 从代理程序返回的“响应数据”也会被 portproxy 原路转回到 WSL。
  - 因此它是完整的 TCP 代理转发，两端数据都经过 iphlpsvc。


## 6）小结（一图读懂）

- 你真正需要给 WSL 的配置是：“Windows 宿主机 IP + 代理端口”。IP 通常可在 WSL 通过 /etc/resolv.conf 的 nameserver 拿到；端口就是你的代理程序暴露的端口（15715）。
- portproxy 仅在 Windows 内工作：在 192.168.32.1:15715 接连接，并把同一台机器里的流量转到 127.0.0.1:15715，再由代理程序出网。请求和响应均由它双向中转。
- 若偶发失败，优先检查：iphlpsvc 状态、监听是否存在、WSL 可达的宿主机 IP 是否变化、IPv6 是否被禁用，必要时重启 iphlpsvc 或重建规则。