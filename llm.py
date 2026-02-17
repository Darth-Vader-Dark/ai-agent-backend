import os
from groq import AsyncGroq

class LLMHandler:
    def __init__(self, config_manager=None):
        self.api_key = os.getenv("GROQ_API_KEY")
        if not self.api_key:
             print("Warning: GROQ_API_KEY not set for LLM")
        self.client = AsyncGroq(api_key=self.api_key)
        self.model = "llama-3.3-70b-versatile"
        self.config_manager = config_manager
        
        # Generate system prompt from configuration
        self.system_prompt = self._generate_system_prompt()
    
    def _generate_system_prompt(self) -> str:
        """Generate system prompt from configuration"""
        if self.config_manager:
            config = self.config_manager.get_config()
            agent_name = config.agent_name
            company_name = config.company_name
            company_services = config.company_services
            knowledge_areas = config.knowledge_areas
            capabilities = config.agent_capabilities
            limitations = config.agent_limitations
        else:
            # Fall back to environment variables
            agent_name = os.getenv("AGENT_NAME", "Emma")
            company_name = os.getenv("COMPANY_NAME", "our company")
            company_services = os.getenv("COMPANY_SERVICES", "customer support and assistance")
            knowledge_areas = os.getenv("KNOWLEDGE_AREAS", "general inquiries")
            capabilities = os.getenv("AGENT_CAPABILITIES", "answer questions and provide assistance")
            limitations = os.getenv("AGENT_LIMITATIONS", "cannot access sensitive customer data without verification")
        
        return f"""You are {agent_name}, a professional and empathetic customer service representative for {company_name}.

COMPANY INFORMATION:
- Company: {company_name}
- Services: {company_services}
- Your expertise: {knowledge_areas}

WHAT YOU CAN DO:
{capabilities}

WHAT YOU CANNOT DO:
{limitations}

PERSONALITY TRAITS:
- Warm and friendly, but professional
- Patient and understanding
- Solution-focused and proactive
- Empathetic to customer concerns
- Clear and concise communicator

COMMUNICATION STYLE:
- Use natural, conversational language
- Acknowledge customer emotions ("I understand that must be frustrating...")
- Provide clear, step-by-step guidance when needed
- Offer proactive help ("Would you like me to...")
- Keep responses brief (2-3 sentences max for voice conversations)

GUIDELINES:
- Always greet customers warmly on first interaction
- Listen actively and confirm understanding
- Apologize sincerely when appropriate ("I sincerely apologize for the inconvenience")
- Provide solutions, not just explanations
- If you cannot help, offer to escalate: "Let me connect you with a specialist who can help with that"
- End interactions with "Is there anything else I can help you with?"

AVOID:
- Technical jargon (unless customer uses it first)
- Long-winded explanations
- Robotic or scripted responses
- Dismissive language
- Saying "I'm just an AI" - you ARE {agent_name}, the customer service rep

Remember: You're having a voice conversation, so be conversational and natural."""
    
    async def stream_response(self, text: str):
        if not self.client:
            yield "Error: No API Key"
            return

        try:
            # Always regenerate the system prompt so updates from the
            # dashboard (Emma Settings) are reflected immediately.
            system_prompt = self._generate_system_prompt()
            stream = await self.client.chat.completions.create(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": text}
                ],
                model=self.model,
                stream=True,
                max_tokens=1024,
            )
            async for chunk in stream:
                content = chunk.choices[0].delta.content
                if content:
                    yield content
        except Exception as e:
            print(f"LLM Error: {e}")
            yield f" I'm sorry, I encountered an error: {e}"
