"""ShortsForge Agent: AI video + voice production pipeline for Shorts creators."""

from .models import Character, Project, Scene, Speaker
from .planner import ProductionPlan, plan_project

__version__ = "0.2.0"
__all__ = ["Character", "Project", "Scene", "Speaker", "ProductionPlan", "plan_project", "__version__"]
