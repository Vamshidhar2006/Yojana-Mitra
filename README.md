
Yojana Mitra is an AI-powered web application designed to help Indian citizens discover, understand, and explore government welfare schemes based on their personal profiles and eligibility requirements.

The platform simplifies access to government welfare information by combining **Retrieval-Augmented Generation (RAG), semantic search, and Generative AI** to provide personalized and context-aware responses.

Instead of manually navigating multiple government portals and reading complex documentation, users can interact with Yojana Mitra to find relevant schemes and understand their benefits, eligibility criteria, and application requirements.

 Key Features

- **Personalized Scheme Discovery:** Explore government schemes based on age, income, state, occupation, gender, and social category.
- **AI-Powered Assistance:** Ask questions about government schemes and receive contextual responses using Google Gemini.
- **RAG-Based Question Answering:** Retrieves relevant scheme information from a structured knowledge base before generating responses.
- **Semantic Search:** Uses vector embeddings and ChromaDB to retrieve relevant information based on the meaning of user queries.
- **Multilingual Support:** Provides assistance in multiple Indian languages, including English, Hindi, Telugu, Tamil, Kannada, Malayalam, Marathi, Gujarati, Bengali, and Odia.
- **Scheme Information:** Browse government schemes and explore their associated details.
- **Custom Language Model:** Includes an experimental custom-trained YojanaLM model for domain-specific question answering.

 Technology Stack

| Component | Technologies |
|---|---|
| Frontend | React, JavaScript, CSS |
| Backend | Python, FastAPI |
| AI Integration | Google Gemini API |
| RAG Pipeline | Retrieval-Augmented Generation |
| Vector Database | ChromaDB |
| Embeddings | Sentence Transformers |
| Data Processing | Pandas, NumPy |
| Custom Model | PyTorch |
| Deployment | Render |

 How It Works

1. Users provide their personal details and enter a question about government schemes.
2. The backend processes the profile and user query.
3. The RAG pipeline retrieves relevant scheme information from the vector database using semantic similarity.
4. Retrieved information is passed to the AI model as contextual input.
5. Google Gemini generates a relevant, context-aware response.
6. The response is displayed through an interactive user interface.

Project Objective

To bridge the information gap between Indian citizens and government welfare initiatives by making scheme discovery easier, more accessible, and understandable through Artificial Intelligence.

Live Application

**[Yojana Mitra – Try the Application](https://yojana-mitra-2.onrender.com/)**

---

*Disclaimer: Yojana Mitra is an informational assistance platform. Users should verify eligibility, scheme availability, and application requirements through the respective official government portals.*
