# SSDGuard for macOS

让 AI 拼命工作，别让 SSD 拼命。

A local macOS disk write monitor for people running AI tools. Alerts by default. Optional automatic pauses are limited to a suspected Antigravity task log rewrite pattern. [English quick start](#english-quick-start)

看到 [Antigravity 用户报告的日志反复写入事件](https://discuss.ai.google.dev/t/antigravity-is-about-to-kill-my-ssd/208954) 后，我写了这个工具。它每 5 秒检查一次能读取的进程写入计数。连续 3 个采样区间达到阈值才提醒。**默认不会暂停任何进程**。

## 安装

在 Mac 终端运行。需要 Apple Command Line Tools，可用 `xcode-select --install` 安装。已在 Apple Silicon、macOS 26 上测试。无需 sudo 或第三方 Python 包。

```sh
git clone --branch v0.1.0 --depth 1 https://github.com/holdmycolor/SSDGuard.git && cd SSDGuard && sh install.sh
```

也可以[下载源码压缩包](https://github.com/holdmycolor/SSDGuard/archive/refs/tags/v0.1.0.zip)，解压后在目录中运行 `sh install.sh`。安装后立即启动，之后每次登录自动运行。系统通知可能被权限或专注模式隐藏，事件也会记入本地日志。

## 查看写入量和健康度

```sh
# 在源码目录中，按需读取 disk0 的 NVMe SMART 数据
sh health.sh

# 显示今日估算写入前十名、大日志数量和语言服务状态
app="$HOME/Library/Application Support/io.github.holdmycolor.ssdguard"
/usr/bin/python3 -B "$app/guard.py" status
tail -20 "$app/events.log"
```

今日排行按进程名汇总，约每分钟保存一次。短命进程、退出前最后的写入、停机期间的写入可能未计入。进程计数不能直接换算为 SSD 磨损。健康检查仅读 disk0，部分设备不支持。寿命消耗百分比是控制器估算值。

## 可选的自动暂停

在源码目录重新运行安装命令切换模式。参数单位为 MiB/s。

```sh
# 开启自动暂停，设置一般进程和 Antigravity 的阈值
sh install.sh --auto-pause --alert 128 --rate 64

# 恢复默认仅告警模式
sh install.sh
```

普通进程持续达到 128 MiB/s 时仅提醒。只有以下条件连续 3 次同时成立，且已开启自动暂停，才会发送 SIGSTOP。

- 进程路径精确匹配 `/Applications/Antigravity.app/Contents/Resources/bin/language_server`，磁盘或逻辑写入达到 64 MiB/s。
- 同一个至少 64 MiB 的 `~/.gemini/antigravity*/brain/*/.system_generated/tasks/task-*.log` 修改时间持续变化，每次文件大小变化不超过 5%。
- 每个区间进程写入量至少达到该日志大小的 80%。

25 秒后尝试用 SIGCONT 恢复。下一次采样仍异常时可再次暂停。**相关性可能误判，也可能漏报。暂停会影响同一语言服务的其他会话，可能引起超时。** 保护期间请检查持续输出的后台命令。若看门狗意外退出，登录服务会尝试重启并恢复它暂停的进程。若无法恢复，请保存工作后重启 Antigravity。此工具不能保证避免硬盘损耗。

## 隐私与卸载

运行时不联网，不读取聊天或任务日志正文。仅在本机保存进程名、写入统计、告警及临时恢复信息。事件日志滚动保留约 768 KiB。卸载后保留本地日志和今日统计供查阅。

```sh
sh "$HOME/Library/Application Support/io.github.holdmycolor.ssdguard/uninstall.sh"
```

开发者可运行 `/usr/bin/python3 -B test_guard.py`。测试使用模拟计数和独立的 sleep 进程。

## English quick start

On macOS with Apple Command Line Tools, run `sh install.sh` from the downloaded source directory. The login agent samples accessible process counters every five seconds. It alerts after three consecutive high-write intervals. Notifications depend on macOS settings. Runtime data stays local.

Run `sh health.sh` for optional NVMe SMART data on supported disk0 devices. Run `sh uninstall.sh` to remove the agent and program. Local event logs and daily estimates remain.

Only `sh install.sh --auto-pause` enables pausing. Repeated updates to a nearly constant large task log plus high writes by Antigravity's language server can trigger a 25-second pause. Pauses can repeat, affect other sessions and cause timeouts. The heuristic may miss writes or misattribute them. Reinstall without flags to return to alerts only.

MIT · Independent project, unaffiliated with Google.
