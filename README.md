# Ìæì Research Paper Simplifier

> AI-powered agentic workflow to make academic papers accessible to everyone

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.28+-red.svg)](https://streamlit.io/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## Ìºü Features

- **Ì≥Ñ Smart PDF Processing** - Upload any research paper for instant analysis
- **Ì≥ö Multi-Level Summaries** - Beginner, Intermediate, and Advanced reading levels
- **Ì∑† Key Concept Extraction** - Automatically identifies main concepts and methodology
- **Ì≥ä Interactive Visualizations** - Concept networks and importance charts
- **Ì¥Ñ Paper Comparison** - Compare 2-3 papers side-by-side
- **Ìæ¥ Flashcard Generator** - Auto-create study materials
- **Ì≥à Quality Metrics** - ROUGE scores and readability analysis
- **Ì≤æ Smart Library** - Persistent storage with tags and favorites
- **Ì¥ç Search & Filter** - Find papers quickly in your library

## ÔøΩÔøΩ Demo

[Add screenshots or demo video here]

## ÔøΩÔøΩ Quick Start

### Prerequisites

- Python 3.10 or higher
- Claude API key from [Anthropic](https://console.anthropic.com/)

### Installation

1. Clone the repository:
```bash
git clone https://github.com/YOUR_USERNAME/research-paper-simplifier.git
cd research-paper-simplifier
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Run the application:
```bash
streamlit run paper_simplifier_backend.py
```

4. Enter your Claude API key in the sidebar and start uploading papers!

## Ì≥¶ Tech Stack

- **Frontend**: Streamlit
- **AI/LLM**: Anthropic Claude API (Sonnet 4)
- **PDF Processing**: PyPDF2
- **Visualizations**: NetworkX, Matplotlib, Plotly
- **Database**: SQLite
- **Quality Metrics**: ROUGE Score, Textstat

## ÌøóÔ∏è Architecture

Multi-agent system with 5 specialized agents:

1. **PDF Extractor Agent** - Text extraction and preprocessing
2. **Content Analyzer Agent** - Structure and concept identification
3. **Simplification Agent** - Multi-level summarization
4. **Quality Evaluator Agent** - ROUGE and readability metrics
5. **Recommender Agent** - Related paper suggestions

## Ì≥ñ Usage

### Upload & Process
1. Navigate to "Upload & Process" page
2. Upload a PDF research paper
3. Select your preferred reading level
4. Click "Start AI Workflow"

### Library Management
- View all processed papers
- Search by title or author
- Add tags for organization
- Mark papers as favorites

### Compare Papers
- Select 2-3 papers from library
- View side-by-side comparison
- Analyze methodology differences
- Compare key findings

### Visualizations
- Interactive concept networks
- Importance bar charts
- Citation relationships

### Generate Flashcards
- Auto-generated study materials
- Export to CSV for Anki/Quizlet

## Ì¥ù Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## Ì≥ù License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Ìπè Acknowledgments

- Built with [Anthropic Claude API](https://www.anthropic.com/)
- Powered by [Streamlit](https://streamlit.io/)
- Inspired by the need for accessible education

## Ì≥ß Contact

[Your Name] - [@your_twitter](https://twitter.com/your_twitter)

Project Link: [https://github.com/YOUR_USERNAME/research-paper-simplifier](https://github.com/YOUR_USERNAME/research-paper-simplifier)

## ‚≠ê Star History

If you find this project helpful, please give it a star!

---

Made with ‚ù§Ô∏è for students and researchers worldwide
