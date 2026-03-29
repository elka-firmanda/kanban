# Installation & Setup Guide

## Prerequisites

- Python 3.11 or higher
- pip package manager

## Installation Steps

### 1. Navigate to project directory
```bash
cd /home/elka/projects/data/kanban_agent
```

### 2. Set environment variables
```bash
# Copy the example env file
cp .env.example .env

# Edit .env and add your OpenRouter API key
# Get one at: https://openrouter.ai/keys
```

### 3. Set Python path
```bash
export PYTHONPATH=/home/elka/projects/data/kanban_agent
```

### 4. Initialize database (optional - happens automatically on first run)
```bash
cd /home/elka/projects/data/kanban_agent
python3 -c "from app.models.seed import init_database; init_database()"
```

### 5. Run the application
```bash
cd /home/elka/projects/data/kanban_agent
python3 run.py
```

The application will start on http://localhost:8000

## Quick Test

### 1. Check if server is running
```bash
curl http://localhost:8000/health
```

Expected response:
```json
{"status": "healthy", "timestamp": "...", "websocket_connections": 0}
```

### 2. Access the web interface
Open your browser and go to: http://localhost:8000

### 3. Create a test task
Click "+ New Task" button and create a task titled "Test Implementation"

### 4. Auto-assign agents
Go to the task detail page and click "Auto-Assign Agents"

### 5. Check the dashboard
Navigate to http://localhost:8000/board/dashboard to see agent workloads

## API Testing

### List all tasks
```bash
curl http://localhost:8000/api/tasks/
```

### List all agents
```bash
curl http://localhost:8000/api/agents/
```

### Create a task
```bash
curl -X POST http://localhost:8000/api/tasks/ \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Implement feature X",
    "description": "Build the new feature",
    "task_type": "story",
    "priority": "high",
    "estimated_hours": 8
  }'
```

### Orchestrate a task (auto-assign agents)
```bash
curl -X POST http://localhost:8000/api/orchestrate/task/1 \
  -H "Content-Type: application/json" \
  -d '{
    "auto_assign": true
  }'
```

## Troubleshooting

### Database issues
If you encounter database errors, delete the database file and restart:
```bash
rm kanban.db
python3 run.py
```

### Port already in use
If port 8000 is taken, you can modify run.py to use a different port:
```python
uvicorn.run("app.main:app", host="0.0.0.0", port=8001, reload=True)
```

### Missing dependencies
If you get import errors, install the core packages:
```bash
pip install --break-system-packages fastapi uvicorn sqlalchemy python-multipart jinja2 httpx websockets aiosqlite
```

### Python path issues
Always run from the project directory:
```bash
cd /home/elka/projects/data/kanban_agent
export PYTHONPATH=/home/elka/projects/data/kanban_agent
python3 run.py
```

## Features Overview

1. **Kanban Board** - Visual task management at `/`
2. **Task Details** - View/edit tasks at `/board/task/{id}`
3. **Dashboard** - Agent workload at `/board/dashboard`
4. **Timeline** - Gantt chart at `/board/timeline`
5. **WebSocket** - Real-time updates at `/ws`
6. **API Docs** - Interactive docs at `/docs`

## Architecture

```
kanban_agent/
├── app/
│   ├── main.py              # FastAPI app with WebSocket
│   ├── models/
│   │   ├── database.py      # SQLAlchemy models
│   │   ├── schemas.py       # Pydantic schemas
│   │   └── seed.py          # Database seeding
│   ├── routers/
│   │   ├── board.py         # Web routes (kanban, dashboard, timeline)
│   │   ├── tasks.py         # Task CRUD API
│   │   ├── agents.py        # Agent management API
│   │   └── orchestration.py # Agent orchestration API
│   ├── services/
│   │   ├── openrouter.py    # LLM integration
│   │   └── orchestrator.py  # Agent coordination
│   ├── static/css/          # Styles
│   └── templates/           # HTML templates
├── requirements.txt
├── run.py
└── README.md
```

## Next Steps

1. Create tasks and organize them into epics/stories/subtasks
2. Use "Auto-Assign Agents" to intelligently match agents to tasks
3. Execute tasks to see LLM-powered agent collaboration
4. Monitor progress via the dashboard and activity feed
5. Use the timeline view for project planning

Enjoy your AI-powered kanban board!
