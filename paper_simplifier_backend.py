import streamlit as st
import anthropic
import PyPDF2
import json
import hashlib
from datetime import datetime
from pathlib import Path
import re
from typing import Dict, List, Optional
import time
import sqlite3
import networkx as nx
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from rouge_score import rouge_scorer
import textstat

# Page config
st.set_page_config(
    page_title="Research Paper Simplifier",
    page_icon="🎓",
    layout="wide"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        text-align: center;
        padding: 2rem 0;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        border-radius: 10px;
        margin-bottom: 2rem;
    }
    .metric-card {
        background: linear-gradient(135deg, #f6f8fb 0%, #e9ecef 100%);
        padding: 1.5rem;
        border-radius: 10px;
        margin: 1rem 0;
    }
    .tag-badge {
        display: inline-block;
        padding: 0.25rem 0.75rem;
        margin: 0.25rem;
        background: #667eea;
        color: white;
        border-radius: 15px;
        font-size: 0.85rem;
    }
</style>
""", unsafe_allow_html=True)

# Database setup
def init_database():
    conn = sqlite3.connect('research_papers.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS papers
                 (id TEXT PRIMARY KEY, 
                  filename TEXT, 
                  title TEXT,
                  authors TEXT,
                  data TEXT,
                  tags TEXT,
                  favorite INTEGER DEFAULT 0,
                  created_at TEXT)''')
    conn.commit()
    conn.close()

# Initialize database
init_database()

# Database operations
def save_paper_to_db(paper_data):
    conn = sqlite3.connect('research_papers.db')
    c = conn.cursor()
    
    # Ensure tags is a list and convert to JSON string
    tags = paper_data.get('tags', [])
    if not isinstance(tags, list):
        tags = []
    
    # Get analysis safely - it might be a dict with nested structures
    analysis = paper_data.get('analysis', {})
    title = str(analysis.get('title', 'Unknown')) if isinstance(analysis, dict) else 'Unknown'
    authors = str(analysis.get('authors', '')) if isinstance(analysis, dict) else ''
    
    # Serialize the entire paper_data to JSON, handling any nested structures
    try:
        paper_json = json.dumps(paper_data, default=str)
    except Exception as e:
        st.error(f"Error serializing paper data: {e}")
        paper_json = json.dumps({'error': 'Failed to serialize'})
    
    c.execute('''INSERT OR REPLACE INTO papers VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
              (str(paper_data['id']), 
               str(paper_data['filename']),
               title,
               authors,
               paper_json,
               json.dumps(tags),
               int(paper_data.get('favorite', 0)),
               str(paper_data['processed_at'])))
    conn.commit()
    conn.close()

def load_papers_from_db():
    conn = sqlite3.connect('research_papers.db')
    c = conn.cursor()
    c.execute('SELECT id, data FROM papers ORDER BY created_at DESC')
    papers = {}
    for row in c.fetchall():
        papers[row[0]] = json.loads(row[1])
    conn.close()
    return papers

def update_paper_tags(paper_id, tags):
    conn = sqlite3.connect('research_papers.db')
    c = conn.cursor()
    c.execute('UPDATE papers SET tags = ? WHERE id = ?', (json.dumps(tags), paper_id))
    conn.commit()
    conn.close()

def toggle_favorite(paper_id, current_status):
    conn = sqlite3.connect('research_papers.db')
    c = conn.cursor()
    new_status = 0 if current_status else 1
    c.execute('UPDATE papers SET favorite = ? WHERE id = ?', (new_status, paper_id))
    conn.commit()
    conn.close()
    return new_status

# Initialize session state
if 'memory' not in st.session_state:
    st.session_state.memory = {
        'papers': load_papers_from_db(),
        'conversations': [],
        'user_preferences': {
            'default_reading_level': 'intermediate',
            'history': []
        }
    }

if 'current_paper' not in st.session_state:
    st.session_state.current_paper = None

if 'agent_logs' not in st.session_state:
    st.session_state.agent_logs = []

if 'selected_papers' not in st.session_state:
    st.session_state.selected_papers = []

# Agent Classes
class Agent:
    """Base Agent class"""
    def __init__(self, name: str, role: str):
        self.name = name
        self.role = role
        self.status = "idle"
    
    def log(self, message: str, status: str = "processing"):
        log_entry = {
            'agent': self.name,
            'message': message,
            'status': status,
            'timestamp': datetime.now().isoformat()
        }
        st.session_state.agent_logs.append(log_entry)
        return log_entry

class PDFExtractorAgent(Agent):
    def __init__(self):
        super().__init__("PDF Extractor", "Text Extraction")
    
    def extract_text(self, pdf_file) -> Dict:
        self.log("Starting PDF text extraction...", "processing")
        try:
            pdf_reader = PyPDF2.PdfReader(pdf_file)
            text = ""
            metadata = {
                'num_pages': len(pdf_reader.pages),
                'extracted_at': datetime.now().isoformat()
            }
            
            for page in pdf_reader.pages:
                text += page.extract_text()
            
            word_count = len(text.split())
            metadata['word_count'] = word_count
            metadata['char_count'] = len(text)
            
            self.log(f"✓ Extracted {metadata['num_pages']} pages, {word_count:,} words", "success")
            return {'text': text, 'metadata': metadata, 'success': True}
        except Exception as e:
            self.log(f"✗ Error: {str(e)}", "error")
            return {'success': False, 'error': str(e)}

class ContentAnalyzerAgent(Agent):
    def __init__(self, api_key: str):
        super().__init__("Content Analyzer", "Structure Analysis")
        self.client = anthropic.Anthropic(api_key=api_key)
    
    def analyze(self, text: str) -> Dict:
        self.log("Analyzing paper structure...", "processing")
        
        prompt = f"""Analyze this research paper and extract information in JSON format:

Paper text: {text[:4000]}...

Return ONLY valid JSON with:
- title
- authors
- abstract
- sections (array)
- key_concepts (array: [{{"concept": "...", "importance": 85}}])
- methodology
- findings (array)
- estimated_citations

Be concise."""

        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=2000,
                messages=[{"role": "user", "content": prompt}]
            )
            
            content = response.content[0].text
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                analysis = json.loads(json_match.group())
                self.log(f"✓ Identified {len(analysis.get('key_concepts', []))} concepts", "success")
                return {'success': True, 'analysis': analysis}
            raise ValueError("No JSON found")
        except Exception as e:
            self.log(f"✗ Error: {str(e)}", "error")
            return {'success': False, 'error': str(e)}

class SimplificationAgent(Agent):
    def __init__(self, api_key: str):
        super().__init__("Simplification Agent", "Multi-level Summarization")
        self.client = anthropic.Anthropic(api_key=api_key)
    
    def simplify(self, text: str, level: str, analysis: Dict) -> Dict:
        self.log(f"Generating {level} summary...", "processing")
        
        level_instructions = {
            'beginner': 'high school level - simple language, no jargon',
            'intermediate': 'undergraduate level - some technical terms',
            'advanced': 'graduate/researcher level - full technical detail'
        }
        
        prompt = f"""Summarize this paper at {level_instructions[level]}:

Title: {analysis.get('title', 'Unknown')}
Key concepts: {', '.join([c.get('concept', '') for c in analysis.get('key_concepts', [])[:5]])}

Text: {text[:3000]}...

Write 200-300 word summary covering: what, methodology, findings, significance."""

        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=800,
                messages=[{"role": "user", "content": prompt}]
            )
            
            summary = response.content[0].text.strip()
            self.log(f"✓ Generated {level} summary", "success")
            return {'success': True, 'summary': summary}
        except Exception as e:
            self.log(f"✗ Error: {str(e)}", "error")
            return {'success': False, 'error': str(e)}

class QualityEvaluatorAgent(Agent):
    def __init__(self, api_key: str):
        super().__init__("Quality Evaluator", "Quality Assessment")
        self.client = anthropic.Anthropic(api_key=api_key)
    
    def evaluate(self, original_text: str, summary: str, level: str) -> Dict:
        self.log("Evaluating quality...", "processing")
        
        # Calculate ROUGE scores
        scorer = rouge_scorer.RougeScorer(['rouge1', 'rouge2', 'rougeL'], use_stemmer=True)
        rouge_scores = scorer.score(original_text[:2000], summary)
        
        # Calculate readability
        flesch_ease = textstat.flesch_reading_ease(summary)
        flesch_grade = textstat.flesch_kincaid_grade(summary)
        
        evaluation = {
            'rouge1': round(rouge_scores['rouge1'].fmeasure * 100, 2),
            'rouge2': round(rouge_scores['rouge2'].fmeasure * 100, 2),
            'rougeL': round(rouge_scores['rougeL'].fmeasure * 100, 2),
            'flesch_ease': round(flesch_ease, 2),
            'flesch_grade': round(flesch_grade, 2),
            'word_count': len(summary.split()),
            'overall_score': round((rouge_scores['rouge1'].fmeasure + rouge_scores['rougeL'].fmeasure) * 50, 2)
        }
        
        self.log(f"✓ Quality score: {evaluation['overall_score']}/100", "success")
        return {'success': True, 'evaluation': evaluation}

# Visualization functions
def create_concept_network(paper_data):
    G = nx.Graph()
    title = paper_data['analysis'].get('title', 'Paper')[:30]
    G.add_node(title, node_type='paper')
    
    for concept in paper_data['analysis'].get('key_concepts', [])[:8]:
        concept_name = concept.get('concept', '')
        importance = concept.get('importance', 50)
        G.add_node(concept_name, node_type='concept', importance=importance)
        G.add_edge(title, concept_name, weight=importance/100)
    
    return G

def plot_concept_network(G):
    fig, ax = plt.subplots(figsize=(12, 8))
    pos = nx.spring_layout(G, k=2, iterations=50)
    
    paper_nodes = [n for n, d in G.nodes(data=True) if d.get('node_type') == 'paper']
    concept_nodes = [n for n, d in G.nodes(data=True) if d.get('node_type') == 'concept']
    
    nx.draw_networkx_nodes(G, pos, nodelist=paper_nodes, node_color='#667eea', 
                          node_size=3000, ax=ax, alpha=0.9)
    nx.draw_networkx_nodes(G, pos, nodelist=concept_nodes, node_color='#48bb78', 
                          node_size=1500, ax=ax, alpha=0.8)
    nx.draw_networkx_edges(G, pos, width=2, alpha=0.5, edge_color='gray', ax=ax)
    nx.draw_networkx_labels(G, pos, font_size=9, font_weight='bold', ax=ax)
    
    ax.set_title("Concept Network", fontsize=16, fontweight='bold')
    ax.axis('off')
    return fig

def create_comparison_table(papers):
    comparison_data = []
    for paper in papers:
        comparison_data.append({
            'Title': paper['analysis'].get('title', 'Unknown')[:40],
            'Authors': paper['analysis'].get('authors', 'Unknown')[:30],
            'Methodology': paper['analysis'].get('methodology', 'N/A')[:40],
            'Key Findings': len(paper['analysis'].get('findings', [])),
            'Key Concepts': len(paper['analysis'].get('key_concepts', []))
        })
    return comparison_data

def generate_flashcards(paper_data):
    flashcards = []
    concepts = paper_data['analysis'].get('key_concepts', [])
    
    for concept in concepts[:10]:
        flashcards.append({
            'Front': f"What is {concept.get('concept', 'Unknown')}?",
            'Back': f"A key concept from '{paper_data['analysis'].get('title', 'the paper')}' with importance rating {concept.get('importance', 0)}/100"
        })
    
    findings = paper_data['analysis'].get('findings', [])
    for i, finding in enumerate(findings[:5], 1):
        flashcards.append({
            'Front': f"Key Finding #{i} from the research",
            'Back': finding
        })
    
    return flashcards

# Main App
def main():
    st.markdown("""
        <div class="main-header">
            <h1>🎓 Research Paper Simplifier - Phase 3</h1>
            <p>Advanced AI Workflow with Visualizations, Comparisons & Quality Metrics</p>
        </div>
    """, unsafe_allow_html=True)
    
    # Sidebar
    with st.sidebar:
        st.header("⚙️ Settings")
        api_key = st.text_input("Claude API Key", type="password")
        
        st.divider()
        
        page = st.radio("📑 Navigation", 
                       ["📤 Upload & Process", 
                        "📚 Library Manager", 
                        "🔄 Compare Papers",
                        "📊 Visualizations",
                        "🎴 Flashcards"])
        
        st.divider()
        
        reading_level = st.selectbox("Reading Level", 
                                     ["beginner", "intermediate", "advanced"], 
                                     index=1)
        
        st.divider()
        
        st.subheader("📊 Library Stats")
        papers = load_papers_from_db()
        st.metric("Total Papers", len(papers))
        favorites = sum(1 for p in papers.values() if p.get('favorite', 0))
        st.metric("Favorites", favorites)
        
        if st.button("🔄 Refresh Library"):
            st.session_state.memory['papers'] = load_papers_from_db()
            st.success("Refreshed!")
    
    if not api_key:
        st.warning("⚠️ Enter your Claude API key in the sidebar")
        st.info("Get your API key: https://console.anthropic.com/")
        return
    
    # PAGE: Upload & Process
    if page == "📤 Upload & Process":
        st.header("📤 Upload Research Paper")
        uploaded_file = st.file_uploader("Choose PDF", type=['pdf'])
        
        if uploaded_file:
            file_hash = hashlib.md5(uploaded_file.getvalue()).hexdigest()
            
            if file_hash in st.session_state.memory['papers']:
                st.success("✓ Paper already processed! Loading from memory...")
                st.session_state.current_paper = st.session_state.memory['papers'][file_hash]
            else:
                if st.button("🚀 Start AI Workflow", type="primary"):
                    st.session_state.agent_logs = []
                    
                    with st.status("🤖 Running Agents...", expanded=True) as status:
                        # Extract
                        extractor = PDFExtractorAgent()
                        extract_result = extractor.extract_text(uploaded_file)
                        
                        if not extract_result['success']:
                            st.error(f"Failed: {extract_result.get('error')}")
                            return
                        
                        text = extract_result['text']
                        metadata = extract_result['metadata']
                        
                        # Analyze
                        analyzer = ContentAnalyzerAgent(api_key)
                        analysis_result = analyzer.analyze(text)
                        
                        if not analysis_result['success']:
                            st.error(f"Failed: {analysis_result.get('error')}")
                            return
                        
                        analysis = analysis_result['analysis']
                        
                        # Simplify
                        simplifier = SimplificationAgent(api_key)
                        summary_result = simplifier.simplify(text, reading_level, analysis)
                        
                        if not summary_result['success']:
                            st.error(f"Failed: {summary_result.get('error')}")
                            return
                        
                        summary = summary_result['summary']
                        
                        # Evaluate
                        evaluator = QualityEvaluatorAgent(api_key)
                        eval_result = evaluator.evaluate(text, summary, reading_level)
                        evaluation = eval_result.get('evaluation', {})
                        
                        status.update(label="✅ Complete!", state="complete")
                    
                    # Save
                    paper_data = {
                        'id': file_hash,
                        'filename': uploaded_file.name,
                        'text': text,
                        'metadata': metadata,
                        'analysis': analysis,
                        'summaries': {reading_level: summary},
                        'evaluations': {reading_level: evaluation},
                        'tags': [],
                        'favorite': 0,
                        'processed_at': datetime.now().isoformat()
                    }
                    
                    save_paper_to_db(paper_data)
                    st.session_state.memory['papers'][file_hash] = paper_data
                    st.session_state.current_paper = paper_data
        
        # Display Results
        if st.session_state.current_paper:
            paper = st.session_state.current_paper
            
            # Agent Logs
            if st.session_state.agent_logs:
                with st.expander("🔍 Agent Activity Log"):
                    for log in st.session_state.agent_logs:
                        st.write(f"**{log['agent']}**: {log['message']}")
            
            st.divider()
            
            # Overview
            st.header("📄 Paper Overview")
            col1, col2, col3 = st.columns(3)
            col1.metric("Pages", paper['metadata']['num_pages'])
            col2.metric("Words", f"{paper['metadata']['word_count']:,}")
            col3.metric("Citations", paper['analysis'].get('estimated_citations', 'N/A'))
            
            st.subheader(paper['analysis'].get('title', 'Unknown'))
            if paper['analysis'].get('authors'):
                st.write(f"**Authors:** {paper['analysis']['authors']}")
            
            # Tags
            st.write("**Tags:**")
            current_tags = paper.get('tags', [])
            tag_input = st.text_input("Add tags (comma-separated)")
            if st.button("Add Tags") and tag_input:
                new_tags = [t.strip() for t in tag_input.split(',')]
                updated_tags = list(set(current_tags + new_tags))
                paper['tags'] = updated_tags
                update_paper_tags(paper['id'], updated_tags)
                st.success("Tags added!")
            
            for tag in current_tags:
                st.markdown(f'<span class="tag-badge">{tag}</span>', unsafe_allow_html=True)
            
            # Favorite
            is_fav = paper.get('favorite', 0)
            if st.button(f"{'⭐ Remove from' if is_fav else '⭐ Add to'} Favorites"):
                paper['favorite'] = toggle_favorite(paper['id'], is_fav)
                st.rerun()
            
            # Summary
            st.divider()
            st.header(f"📝 Summary ({reading_level.title()})")
            summary = paper['summaries'].get(reading_level, "No summary")
            st.info(summary)
            
            # Quality Metrics
            if reading_level in paper['evaluations']:
                eval_data = paper['evaluations'][reading_level]
                st.subheader("📊 Quality Metrics")
                
                col1, col2, col3, col4 = st.columns(4)
                col1.metric("ROUGE-1", f"{eval_data.get('rouge1', 0)}%")
                col2.metric("ROUGE-L", f"{eval_data.get('rougeL', 0)}%")
                col3.metric("Readability", f"{eval_data.get('flesch_ease', 0)}")
                col4.metric("Overall", f"{eval_data.get('overall_score', 0)}/100")
            
            # Key Concepts
            st.divider()
            st.header("🧠 Key Concepts")
            for concept in paper['analysis'].get('key_concepts', []):
                importance = concept.get('importance', 50)
                st.write(f"**{concept.get('concept', 'Unknown')}**")
                st.progress(importance / 100)
            
            # Export
            st.divider()
            st.header("📥 Export Options")
            col1, col2, col3 = st.columns(3)
            
            with col1:
                if st.button("📄 Export as Markdown"):
                    md_content = f"""# {paper['analysis'].get('title', 'Unknown')}

**Authors:** {paper['analysis'].get('authors', 'Unknown')}

## Summary
{summary}

## Key Concepts
{chr(10).join([f"- {c.get('concept', '')}" for c in paper['analysis'].get('key_concepts', [])])}

## Findings
{chr(10).join([f"{i}. {f}" for i, f in enumerate(paper['analysis'].get('findings', []), 1)])}
"""
                    st.download_button("Download MD", md_content, f"{paper['filename']}.md", "text/markdown")
            
            with col2:
                if st.button("📊 Export as JSON"):
                    json_data = json.dumps(paper, indent=2)
                    st.download_button("Download JSON", json_data, f"{paper['filename']}.json", "application/json")
    
    # PAGE: Library Manager
    elif page == "📚 Library Manager":
        st.header("📚 Paper Library")
        
        papers = load_papers_from_db()
        
        if not papers:
            st.info("No papers in library yet. Upload some papers!")
            return
        
        # Search
        search = st.text_input("🔍 Search papers")
        filter_fav = st.checkbox("⭐ Show only favorites")
        
        # Filter
        filtered_papers = papers
        if search:
            filtered_papers = {k: v for k, v in papers.items() 
                             if search.lower() in v['analysis'].get('title', '').lower()}
        if filter_fav:
            filtered_papers = {k: v for k, v in filtered_papers.items() 
                             if v.get('favorite', 0)}
        
        # Display
        for paper_id, paper in filtered_papers.items():
            with st.expander(f"{'⭐ ' if paper.get('favorite') else ''}{paper['analysis'].get('title', 'Unknown')[:60]}"):
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.write(f"**File:** {paper['filename']}")
                    st.write(f"**Authors:** {paper['analysis'].get('authors', 'Unknown')}")
                    st.write(f"**Processed:** {paper['processed_at'][:10]}")
                    
                    tags = paper.get('tags', [])
                    if tags:
                        st.write("**Tags:**")
                        for tag in tags:
                            st.markdown(f'<span class="tag-badge">{tag}</span>', unsafe_allow_html=True)
                
                with col2:
                    if st.button("View", key=f"view_{paper_id}"):
                        st.session_state.current_paper = paper
                        st.success("Paper loaded!")
                    
                    if st.button("Select for Compare", key=f"select_{paper_id}"):
                        if paper_id not in st.session_state.selected_papers:
                            st.session_state.selected_papers.append(paper_id)
                            st.success("Added to comparison!")
    
    # PAGE: Compare Papers
    elif page == "🔄 Compare Papers":
        st.header("🔄 Compare Papers")
        
        if len(st.session_state.selected_papers) < 2:
            st.warning("Select at least 2 papers from Library Manager")
            return
        
        papers_to_compare = [st.session_state.memory['papers'][pid] 
                            for pid in st.session_state.selected_papers[:3]]
        
        # Comparison Table
        st.subheader("📊 Overview Comparison")
        comparison = create_comparison_table(papers_to_compare)
        st.table(comparison)
        
        # Side-by-side
        st.subheader("📑 Detailed Comparison")
        cols = st.columns(len(papers_to_compare))
        
        for i, paper in enumerate(papers_to_compare):
            with cols[i]:
                st.write(f"**{paper['analysis'].get('title', 'Unknown')[:30]}**")
                st.write(f"Pages: {paper['metadata']['num_pages']}")
                st.write(f"Words: {paper['metadata']['word_count']:,}")
                
                st.write("**Key Concepts:**")
                for c in paper['analysis'].get('key_concepts', [])[:5]:
                    st.write(f"- {c.get('concept', '')}")
        
        if st.button("Clear Selection"):
            st.session_state.selected_papers = []
            st.rerun()
    
    # PAGE: Visualizations
    elif page == "📊 Visualizations":
        st.header("📊 Visualizations")
        
        if not st.session_state.current_paper:
            st.warning("Load a paper first!")
            return
        
        paper = st.session_state.current_paper
        
        # Concept Network
        st.subheader("🕸️ Concept Network")
        G = create_concept_network(paper)
        fig = plot_concept_network(G)
        st.pyplot(fig)
        
        # Concept Importance Chart
        st.subheader("📈 Concept Importance")
        concepts = paper['analysis'].get('key_concepts', [])
        if concepts:
            fig = go.Figure(data=[
                go.Bar(x=[c.get('concept', '') for c in concepts[:8]], 
                       y=[c.get('importance', 0) for c in concepts[:8]],
                       marker_color='#667eea')
            ])
            fig.update_layout(title="Key Concepts by Importance", 
                            xaxis_title="Concept", 
                            yaxis_title="Importance")
            st.plotly_chart(fig)
    
    # PAGE: Flashcards
    elif page == "🎴 Flashcards":
        st.header("🎴 Study Flashcards")
        
        if not st.session_state.current_paper:
            st.warning("Load a paper first!")
            return
        
        paper = st.session_state.current_paper
        flashcards = generate_flashcards(paper)
        
        st.info(f"Generated {len(flashcards)} flashcards for studying")
        
        for i, card in enumerate(flashcards, 1):
            with st.expander(f"Card {i}: {card['Front']}"):
                st.write("**Answer:**")
                st.write(card['Back'])
        
        # Export flashcards
        if st.button("📥 Export as CSV"):
            csv_content = "Front,Back\n"
            for card in flashcards:
                csv_content += f'"{card["Front"]}","{card["Back"]}"\n'
            st.download_button("Download Flashcards", csv_content, "flashcards.csv", "text/csv")

if __name__ == "__main__":
    main()