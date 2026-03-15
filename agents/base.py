"""Core agent framework — base classes for all agents."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional
import uuid


class TaskStatus(str, Enum):
    """Status of an agent task."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class AgentTask:
    """A task to be executed by an agent.
    
    Attributes:
        task_id: Unique identifier for this task.
        agent_name: Name of the agent to execute this task.
        input_data: Input data for the task (file path, text, etc.).
        metadata: Additional metadata for the task.
    """
    agent_name: str
    input_data: Any
    task_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    metadata: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class AgentResult:
    """Result returned by an agent after execution.
    
    Attributes:
        task_id: The task this result belongs to.
        status: Final status of the task.
        data: The output data (JSON, text, etc.).
        errors: List of errors encountered during execution.
        metadata: Processing metadata (time taken, records processed, etc.).
    """
    task_id: str
    status: TaskStatus
    data: Any = None
    errors: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    completed_at: datetime = field(default_factory=datetime.now)


@dataclass
class AgentMessage:
    """Message for inter-agent communication.
    
    Used when agents need to pass data to each other in a pipeline.
    """
    from_agent: str
    to_agent: str
    content: Any
    message_type: str = "data"
    correlation_id: str = field(default_factory=lambda: str(uuid.uuid4()))


class BaseAgent(ABC):
    """Abstract base class for all agents.
    
    To create a new agent:
    1. Inherit from BaseAgent
    2. Set `name` and `description`
    3. Implement `execute(task)` method
    4. Register with AgentRegistry
    
    Example:
        class MyAgent(BaseAgent):
            name = "my-agent"
            description = "Does something useful"
            
            async def execute(self, task: AgentTask) -> AgentResult:
                result = process(task.input_data)
                return AgentResult(
                    task_id=task.task_id,
                    status=TaskStatus.COMPLETED,
                    data=result
                )
    """
    
    name: str = "base-agent"
    description: str = "Base agent"
    version: str = "1.0.0"
    
    def __init__(self):
        self._status = TaskStatus.PENDING
        self._current_task_id: Optional[str] = None
    
    @abstractmethod
    async def execute(self, task: AgentTask) -> AgentResult:
        """Execute a task and return the result.
        
        Args:
            task: The task to execute.
            
        Returns:
            AgentResult with the output data or errors.
        """
        pass
    
    def get_status(self) -> dict:
        """Get the current status of this agent."""
        return {
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "status": self._status.value,
            "current_task_id": self._current_task_id,
        }
    
    async def run(self, task: AgentTask) -> AgentResult:
        """Run a task with status tracking. Wraps execute()."""
        self._status = TaskStatus.RUNNING
        self._current_task_id = task.task_id
        try:
            result = await self.execute(task)
            self._status = TaskStatus.COMPLETED
            return result
        except Exception as e:
            self._status = TaskStatus.FAILED
            return AgentResult(
                task_id=task.task_id,
                status=TaskStatus.FAILED,
                errors=[str(e)]
            )
        finally:
            self._current_task_id = None
