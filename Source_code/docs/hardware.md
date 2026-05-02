# AgentPro – Hardware & AI Requirements

Your app works perfectly with or without AI!

### Recommended Models for CPU (Requirement 5)
- **phi-3**: Use 'phi3:mini' – fast on CPU, excellent for insights.
- **Quantized Llama3**: Use 'llama3:8b-instruct-q4_0' – efficient for larger datasets.
- **Minimum RAM**: 8GB (4GB possible with quantized models).
- **Fallback**: App always works – shows basic stats if AI unavailable.

### Install AI
```bash
pip install ollama
ollama pull phi3:mini              # phi-3 for CPU (fast, 2–4 sec)
ollama pull llama3:8b-instruct-q4_0  # Quantized Llama3 for CPU