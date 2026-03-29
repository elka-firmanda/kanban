from app.models.database import Agent, AgentRole, get_engine, init_db
from sqlalchemy.orm import sessionmaker


def seed_agents(session):
    """Seed the database with initial agent definitions."""
    agents = [
        Agent(
            name="Architect",
            role=AgentRole.ARCHITECT,
            model="anthropic/claude-3.5-sonnet",
            description="Designs system architecture, defines technical approach, and creates high-level designs",
            max_concurrent_tasks=2,
        ),
        Agent(
            name="Coder",
            role=AgentRole.CODER,
            model="anthropic/claude-3.5-sonnet",
            description="Writes, modifies, and implements code based on requirements",
            max_concurrent_tasks=3,
        ),
        Agent(
            name="Reviewer",
            role=AgentRole.REVIEWER,
            model="anthropic/claude-3.5-sonnet",
            description="Reviews code for quality, security, and best practices",
            max_concurrent_tasks=4,
        ),
        Agent(
            name="Tester",
            role=AgentRole.TESTER,
            model="openai/gpt-4o",
            description="Writes and executes tests, validates functionality",
            max_concurrent_tasks=3,
        ),
        Agent(
            name="Debugger",
            role=AgentRole.DEBUGGER,
            model="anthropic/claude-3.5-sonnet",
            description="Identifies, investigates, and fixes bugs and issues",
            max_concurrent_tasks=2,
        ),
        Agent(
            name="Optimizer",
            role=AgentRole.OPTIMIZER,
            model="openai/gpt-4o",
            description="Improves performance, reduces resource usage, and optimizes algorithms",
            max_concurrent_tasks=2,
        ),
        Agent(
            name="Documenter",
            role=AgentRole.DOCUMENTER,
            model="openai/gpt-4o-mini",
            description="Creates and maintains documentation, code comments, and user guides",
            max_concurrent_tasks=4,
        ),
    ]

    for agent in agents:
        session.add(agent)

    session.commit()
    print(f"Created {len(agents)} agents")


def init_database(db_path: str = "kanban.db"):
    """Initialize the database with tables and seed data."""
    engine = get_engine(db_path)
    init_db(engine)

    Session = sessionmaker(bind=engine)
    session = Session()

    # Check if agents already exist
    existing = session.query(Agent).count()
    if existing == 0:
        seed_agents(session)
        print(f"Database initialized at {db_path}")
    else:
        print(f"Database already has {existing} agents")

    session.close()


if __name__ == "__main__":
    init_database()
