FROM python:3.10-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy bot code
COPY . .

# Mount a volume here to keep reminders across restarts and deploys
ENV DATA_DIR=/app/data

# Set default command
CMD ["python", "reminder_bot.py"]
