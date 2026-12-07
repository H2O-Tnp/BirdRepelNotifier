# BirdRepelNotifier

A Discord bot for the BirdRepelNotifier project.

## Prerequisites

- **Python 3.8+** installed
- A Discord bot application from the [Discord Developer Portal](https://discord.com/developers/applications) with **Message Content Intent** enabled (**Bot** → **Privileged Gateway Intents** → toggle **Message Content Intent** on)

## 1. Configure Environment Variables

Create a `.env` file in the project root directory and add your bot token:

```env
DISCORD_TOKEN=your_discord_bot_token_here
```

## 2. Setup & Run

### macOS

1. Open Terminal in the project directory.
2. Create and activate a virtual environment (recommended):
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install discord.py python-dotenv
   ```
4. Run the bot:
   ```bash
   python3 bot.py
   ```

> **macOS SSL Error (`CERTIFICATE_VERIFY_FAILED`)**
> If you installed Python from python.org and see an `SSLCertVerificationError` when starting the bot, run Python's bundled certificate installer once (replace `3.15` with your Python version):
> ```bash
> "/Applications/Python 3.15/Install Certificates.command"
> ```

### Windows

1. Open PowerShell or Command Prompt in the project directory.
2. Create and activate a virtual environment (recommended):
   - **PowerShell:**
     ```powershell
     python -m venv venv
     .\venv\Scripts\Activate.ps1
     ```
     *(If PowerShell blocks script execution, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` once first.)*
   - **Command Prompt (cmd):**
     ```cmd
     python -m venv venv
     venv\Scripts\activate.bat
     ```
3. Install dependencies:
   ```bash
   pip install discord.py python-dotenv
   ```
4. Run the bot:
   ```bash
   python bot.py
   ```

## 3. Verify

When started successfully, the terminal prints:

```text
Logged in as <BotName>#<Tag>
```

Send `!ping` in a Discord channel where the bot has **View Channels** and **Send Messages** permissions, and it should reply with `Pong!`.

