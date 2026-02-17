import os
import json
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field

class EmmaConfig(BaseModel):
    """Emma AI Configuration Model"""
    agent_name: str = Field(default="Emma", description="AI agent name")
    company_name: str = Field(default="Your Company Name", description="Company name")
    company_services: str = Field(
        default="general customer support, product inquiries, order status, technical assistance, and billing questions",
        description="Services offered by the company"
    )
    knowledge_areas: str = Field(
        default="product features, pricing, account management, troubleshooting, returns and refunds",
        description="Areas of expertise"
    )
    agent_capabilities: str = Field(
        default="answer questions, provide product information, help with orders, troubleshoot issues, escalate complex problems",
        description="What the agent can do"
    )
    agent_limitations: str = Field(
        default="cannot process payments directly, cannot access customer accounts without verification, cannot make promises about delivery dates without checking systems",
        description="What the agent cannot do"
    )
    personality_warmth: float = Field(default=0.8, ge=0.0, le=1.0, description="Warmth level")
    personality_formality: float = Field(default=0.6, ge=0.0, le=1.0, description="Formality level")
    personality_empathy: float = Field(default=0.9, ge=0.0, le=1.0, description="Empathy level")
    personality_proactiveness: float = Field(default=0.7, ge=0.0, le=1.0, description="Proactiveness level")

class ConfigManager:
    """Manages Emma configuration with Redis persistence"""
    
    def __init__(self, redis_client=None):
        self.redis = redis_client
        self.config_key = "emma:config"
        self._cache = None
    
    def _load_from_env(self) -> EmmaConfig:
        """Load configuration from environment variables"""
        return EmmaConfig(
            agent_name=os.getenv("AGENT_NAME", "Emma"),
            company_name=os.getenv("COMPANY_NAME", "Your Company Name"),
            company_services=os.getenv("COMPANY_SERVICES", EmmaConfig.__fields__['company_services'].default),
            knowledge_areas=os.getenv("KNOWLEDGE_AREAS", EmmaConfig.__fields__['knowledge_areas'].default),
            agent_capabilities=os.getenv("AGENT_CAPABILITIES", EmmaConfig.__fields__['agent_capabilities'].default),
            agent_limitations=os.getenv("AGENT_LIMITATIONS", EmmaConfig.__fields__['agent_limitations'].default),
            personality_warmth=float(os.getenv("PERSONALITY_WARMTH", "0.8")),
            personality_formality=float(os.getenv("PERSONALITY_FORMALITY", "0.6")),
            personality_empathy=float(os.getenv("PERSONALITY_EMPATHY", "0.9")),
            personality_proactiveness=float(os.getenv("PERSONALITY_PROACTIVENESS", "0.7"))
        )
    
    def get_config(self) -> EmmaConfig:
        """Get current configuration from Redis or environment"""
        # Check cache first
        if self._cache:
            return self._cache
        
        # Try Redis
        if self.redis:
            try:
                config_json = self.redis.get(self.config_key)
                if config_json:
                    config_dict = json.loads(config_json)
                    self._cache = EmmaConfig(**config_dict)
                    return self._cache
            except Exception as e:
                print(f"Error loading config from Redis: {e}")
        
        # Fall back to environment
        self._cache = self._load_from_env()
        return self._cache
    
    def update_config(self, config: EmmaConfig) -> bool:
        """Update configuration in Redis"""
        try:
            config_json = config.model_dump_json()
            
            if self.redis:
                self.redis.set(self.config_key, config_json)
            
            # Update cache
            self._cache = config
            return True
        except Exception as e:
            print(f"Error updating config: {e}")
            return False
    
    def reset_to_defaults(self) -> EmmaConfig:
        """Reset configuration to defaults"""
        default_config = EmmaConfig()
        self.update_config(default_config)
        return default_config
    
    @staticmethod
    def get_presets() -> Dict[str, Dict[str, Any]]:
        """Get predefined personality presets"""
        return {
            "friendly_professional": {
                "name": "Friendly Professional",
                "description": "Warm and approachable while maintaining professionalism",
                "personality_warmth": 0.8,
                "personality_formality": 0.6,
                "personality_empathy": 0.9,
                "personality_proactiveness": 0.7
            },
            "formal_corporate": {
                "name": "Formal Corporate",
                "description": "Professional and formal tone for corporate environments",
                "personality_warmth": 0.5,
                "personality_formality": 0.9,
                "personality_empathy": 0.7,
                "personality_proactiveness": 0.5
            },
            "casual_friendly": {
                "name": "Casual Friendly",
                "description": "Relaxed and friendly for casual customer interactions",
                "personality_warmth": 0.9,
                "personality_formality": 0.3,
                "personality_empathy": 0.8,
                "personality_proactiveness": 0.8
            }
        }
