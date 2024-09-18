To deploy your Telegram bot on a new VPS running Ubuntu, follow these steps:

1. Connect to your VPS via SSH. NOT root, use your user account.

2. Update the system and install required packages:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install python3 python3-pip python3-venv -y
```

3. Create a directory for your bot and navigate to it:

```bash
mkdir telegram_bot
cd telegram_bot
```

4. Copy your bot code to the VPS. You can use SCP, SFTP, or simply create a new file and paste the code:

```bash
nano reminder_bot.py
# Paste your code here, then save and exit (Ctrl+X, Y, Enter)
```

5. Create a virtual environment and activate it:

```bash
python3 -m venv venv
source venv/bin/activate
```

6. Install the required packages:

```bash
pip install python-telegram-bot python-dotenv aiohttp python-telegram-bot[job-queue]"
```

7. Create a `.env` file to store your bot token:

```bash
nano .env
# Add the following line, replacing YOUR_BOT_TOKEN with your actual token:
BOT_TOKEN=YOUR_BOT_TOKEN
```

8. Test your bot by running it:

```bash
python3 reminder_bot.py
```

If it works correctly, you can stop it (Ctrl+C) and proceed to set it up to run continuously.

9. Install screen to run the bot in the background:

```bash
sudo apt install screen -y
```

10. Start a new screen session and run your bot:

```bash
screen -S telegram_bot
python3 reminder_bot.py
```

11. Detach from the screen session by pressing Ctrl+A, then D.

Your bot should now be running in the background. To reattach to the screen session later, use:

```bash
screen -r telegram_bot
```

To ensure your bot starts automatically after a system reboot, you can create a systemd service:

12. Create a systemd service file:

```bash
sudo nano /etc/systemd/system/telegram_bot.service
```

13. Add the following content (adjust paths as necessary):

```ini
[Unit]
Description=Telegram Reminder Bot
After=network.target

[Service]
ExecStart=/home/your_username/telegram_bot/venv/bin/python3 /home/your_username/telegram_bot/reminder_bot.py
WorkingDirectory=/home/your_username/telegram_bot
User=your_username
Group=your_username
Restart=always

[Install]
WantedBy=multi-user.target
```

14. Save the file and exit.

15. Enable and start the service:

```bash
sudo systemctl enable telegram_bot.service
sudo systemctl start telegram_bot.service
```

Now your bot will start automatically on system boot and restart if it crashes.

Remember to secure your VPS by setting up a firewall, disabling root SSH access, and keeping the system updated regularly.