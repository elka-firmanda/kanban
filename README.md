# Kanban Agent Orchestrator

AI-powered kanban board with multi-agent collaboration. Features real-time updates, skill-based agent matching, and LLM integration via OpenRouter.

## Features

- **Kanban Board**: Visual task management with drag-and-ready columns
- **Multi-Agent System**: 7 specialized AI agents (Architect, Coder, Reviewer, Tester, Debugger, Optimizer, Documenter)
- **Smart Assignment**: Skill-based agent matching and orchestration
- **Real-time Collaboration**: WebSocket-powered live updates
- **Task Hierarchy**: Epics → Stories → Subtasks with dependencies
- **Activity Feed**: Track all agent actions and task changes
- **Workload Dashboard**: Monitor agent capacity and assignments
- **Timeline/Gantt View**: Visualize task schedules and progress
- **Threaded Discussions**: Agent-to-agent and human-to-agent communication

## Quick Start

1. **Install dependencies**:
```bash
pip install -r requirements.txt
```

2. **Set environment variable** (for LLM integration):
```bash
export OPENROUTER_API_KEY="your-api-key-here"
```

3. **Run the application**:
```bash
python run.py
```

4. **Open browser**: http://localhost:8000

## Architecture

- **Backend**: FastAPI with SQLAlchemy (SQLite)
- **Frontend**: HTMX + Alpine.js + Tailwind CSS
- **Database**: SQLite with models for Tasks, Agents, Assignments, Comments, Activities
- **Real-time**: WebSocket connections for live updates
- **AI**: OpenRouter API supporting multiple LLM providers

## API Endpoints

### Tasks
- `GET /api/tasks/` - List all tasks
- `POST /api/tasks/` - Create new task
- `GET /api/tasks/{id}` - Get task details
- `PATCH /api/tasks/{id}` - Update task
- `PATCH /api/tasks/{id}/status` - Update task status
- `DELETE /api/tasks/{id}` - Delete task

### Agents
- `GET /api/agents/` - List all agents
- `POST /api/agents/` - Create new agent
- `GET /api/agents/{id}` - Get agent details
- `GET /api/agents/{id}/workload` - Get agent workload
- `GET /api/agents/dashboard/workload` - Full workload dashboard

### Orchestration
- `POST /api/orchestrate/task/{id}` - Auto-assign agents to task
- `POST /api/orchestrate/task/{id}/execute` - Execute task with assigned agents
- `POST /api/orchestrate/task/{id}/collaborate` - Multi-agent collaboration
- `GET /api/orchestrate/matches/{id}` - Get best agent matches

## Agent Roles

1. **Architect**: System design, technical planning
2. **Coder**: Implementation, feature development
3. **Reviewer**: Code review, quality assurance
4. **Tester**: Test writing, validation
5. **Debugger**: Bug fixing, issue investigation
6. **Optimizer**: Performance improvements
7. **Documenter**: Documentation, guides

## Configuration

Environment variables:
- `OPENROUTER_API_KEY` - API key for LLM access
- `DATABASE_URL` - SQLite database path (default: `kanban.db`)

## Development

The system includes:
- Automatic database initialization with 7 pre-configured agents
- WebSocket for real-time board updates
- HTMX for dynamic interactions
- Alpine.js for reactive UI components

## License

MIT
