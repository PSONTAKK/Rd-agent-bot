"""Agent Registry — central registry for discovering and dispatching tasks to agents."""

from typing import Optional
from .base import BaseAgent, AgentTask, AgentResult, TaskStatus


class AgentRegistry:
    """Singleton registry for all agents.
    
    Usage:
        registry = AgentRegistry()
        registry.register(PDFExtractorAgent())
        
        # Dispatch a task
        result = await registry.dispatch(task)
        
        # List all agents
        agents = registry.list_all()
    """
    
    _instance: Optional["AgentRegistry"] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._agents: dict[str, BaseAgent] = {}
        return cls._instance
    
    def register(self, agent: BaseAgent) -> None:
        """Register an agent with the registry.
        
        Args:
            agent: An instance of a BaseAgent subclass.
            
        Raises:
            ValueError: If an agent with the same name is already registered.
        """
        if agent.name in self._agents:
            raise ValueError(f"Agent '{agent.name}' is already registered.")
        self._agents[agent.name] = agent
    
    def get(self, name: str) -> Optional[BaseAgent]:
        """Get an agent by name."""
        return self._agents.get(name)
    
    def list_all(self) -> list[dict]:
        """List all registered agents with their status."""
        return [agent.get_status() for agent in self._agents.values()]
    
    async def dispatch(self, task: AgentTask) -> AgentResult:
        """Dispatch a task to the appropriate agent.
        
        Args:
            task: The task to dispatch. task.agent_name determines which agent runs it.
            
        Returns:
            AgentResult from the agent.
            
        Raises:
            ValueError: If no agent is found for the given name.
        """
        agent = self._agents.get(task.agent_name)
        if agent is None:
            return AgentResult(
                task_id=task.task_id,
                status=TaskStatus.FAILED,
                errors=[f"No agent found with name '{task.agent_name}'. "
                        f"Available: {list(self._agents.keys())}"]
            )
        return await agent.run(task)
    
    def reset(self) -> None:
        """Clear all registered agents. Useful for testing."""
        self._agents.clear()


# Global registry instance
registry = AgentRegistry()
