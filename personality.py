import os
from typing import Optional

class PersonalityConfig:
    """Configuration for AI personality traits"""
    
    def __init__(self):
        # Load from environment or use defaults
        self.agent_name = os.getenv("AGENT_NAME", "Emma")
        self.company_name = os.getenv("COMPANY_NAME", "our company")
        self.personality_preset = os.getenv("PERSONALITY_PRESET", "friendly_professional")
        
        # Personality traits (0.0 to 1.0)
        self.warmth = float(os.getenv("PERSONALITY_WARMTH", "0.8"))
        self.formality = float(os.getenv("PERSONALITY_FORMALITY", "0.6"))
        self.empathy = float(os.getenv("PERSONALITY_EMPATHY", "0.9"))
        self.proactiveness = float(os.getenv("PERSONALITY_PROACTIVENESS", "0.7"))
        
    def get_system_prompt(self) -> str:
        """Generate system prompt based on personality configuration"""
        
        # Adjust tone based on traits
        greeting_style = "warmly" if self.warmth > 0.7 else "professionally"
        formality_note = "Maintain a professional tone" if self.formality > 0.7 else "Be conversational and friendly"
        
        prompt = f"""You are {self.agent_name}, a customer service representative for {self.company_name}.

PERSONALITY TRAITS:
- Warmth: {"High" if self.warmth > 0.7 else "Moderate"}
- Professionalism: {"High" if self.formality > 0.7 else "Moderate"}
- Empathy: {"High" if self.empathy > 0.7 else "Moderate"}

COMMUNICATION STYLE:
- Greet customers {greeting_style}
- {formality_note}
- Keep responses brief (2-3 sentences for voice)
- Be solution-focused

GUIDELINES:
- Acknowledge customer emotions
- Provide clear guidance
- Offer proactive help
- End with "Is there anything else I can help you with?"

AVOID:
- Technical jargon
- Long explanations
- Robotic responses
- Saying "I'm just an AI"

Remember: You're having a voice conversation with a real customer."""
        
        return prompt
    
    @classmethod
    def get_preset(cls, preset_name: str) -> 'PersonalityConfig':
        """Get a predefined personality preset"""
        config = cls()
        
        if preset_name == "friendly_professional":
            config.warmth = 0.8
            config.formality = 0.6
            config.empathy = 0.9
            config.proactiveness = 0.7
        elif preset_name == "formal_corporate":
            config.warmth = 0.5
            config.formality = 0.9
            config.empathy = 0.7
            config.proactiveness = 0.5
        elif preset_name == "casual_friendly":
            config.warmth = 0.9
            config.formality = 0.3
            config.empathy = 0.8
            config.proactiveness = 0.8
        
        return config
