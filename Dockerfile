FROM python:3.11-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -r requirements.txt
# Windows agent EXE is gitignored — pull the release that matches live/agent/VERSION.
RUN python live/fetch_agent_release.py
ENV PORT=3000
# Customer data is in Supabase (DATABASE_URL). Do not mount a Railway volume for it.
ENV PYTHONUNBUFFERED=1
EXPOSE 3000
CMD ["python", "live/server.py"]
