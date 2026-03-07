# GitHub Bounty Notifier

定时检查 GitHub 上新的 bounty / bug bounty / security bounty / reward 相关 **Issue/PR** 和 **Repository**，发现新条目后发送邮件通知，并通过本地状态文件去重，避免重复发。

## 1. 安装

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 2. 配置 `.env`

```bash
cp .env.example .env
```

编辑 `.env`（至少要有以下四个）：

- `GITHUB_TOKEN`
- `EMAIL_USER`
- `EMAIL_PASS`
- `TO_EMAIL`

其余可选项：

- `SMTP_SERVER`（默认 `smtp.gmail.com`）
- `SMTP_PORT`（默认 `587`）
- `CHECK_INTERVAL_MINUTES`（默认 `30`）
- `LOOKBACK_HOURS`（默认 `24`）
- `MAX_RESULTS`（默认 `20`）

> 提示：如果你用 Gmail，通常需要使用应用专用密码（App Password）。

## 3. 运行

```bash
python github_bounty_notifier.py
```

程序会：
1. 每隔 `CHECK_INTERVAL_MINUTES` 分钟检查一次；
2. 找到新条目后发邮件；
3. 把已通知条目保存到 `seen_items.json`，后续不会重复发送。

---

## Windows PowerShell 运行方式

```powershell
cd your_project_path
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
python .\github_bounty_notifier.py
```

### 可选：Windows 计划任务后台运行

可用「任务计划程序」定时启动：

- Program/script: `python`
- Add arguments: `github_bounty_notifier.py`
- Start in: 项目目录

---

## Linux 服务器运行方式

### 方式 A：直接运行（前台）

```bash
cd /path/to/project
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env
python3 github_bounty_notifier.py
```

### 方式 B：systemd 后台守护（推荐）

新建 `/etc/systemd/system/github-bounty-notifier.service`：

```ini
[Unit]
Description=GitHub Bounty Notifier
After=network.target

[Service]
Type=simple
WorkingDirectory=/path/to/project
ExecStart=/path/to/project/.venv/bin/python /path/to/project/github_bounty_notifier.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

启用并启动：

```bash
sudo systemctl daemon-reload
sudo systemctl enable github-bounty-notifier
sudo systemctl start github-bounty-notifier
sudo systemctl status github-bounty-notifier
```

查看日志：

```bash
sudo journalctl -u github-bounty-notifier -f
```
