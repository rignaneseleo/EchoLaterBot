# EchoLaterBot

## Setup

1. Create a virtual environment:
   ```
   python3 -m venv venv
   ```

2. Activate the virtual environment:
   - On macOS and Linux:
     ```
     source venv/bin/activate
     ```
   - On Windows:
     ```
     venv\Scripts\activate
     ```

3. Install dependencies:
   ```
   pip install "python-telegram-bot[job-queue]"
   ```

4. Create a `.env` file in the project root:
   ```
   BOT_TOKEN=your_bot_token_here
   ```

5. Run the bot:
   ```
   python reminder_bot.py
   ```

## Configuration

- Ensure your `.env` file contains the necessary bot token.
- Adjust any other configuration parameters in `reminder_bot.py` as needed.

## Development

- Use `pip freeze > requirements.txt` to update dependencies.
- Follow PEP 8 style guidelines for Python code.

## Deployment

- Set up appropriate environment variables on your hosting platform.
- Ensure the job queue is properly configured for your hosting environment.