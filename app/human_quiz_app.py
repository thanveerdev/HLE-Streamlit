#!/usr/bin/env python3
"""
Humanity's Last Exam - Human Benchmarking Quiz App
A web-based quiz application to benchmark human performance on academic questions.
"""

import streamlit as st
import json
import random
import time
import pandas as pd
from datetime import datetime
import plotly.express as px
import plotly.graph_objects as go
from typing import Dict, List, Optional, Tuple
import os
import requests
import uuid
from core.hle_database_loader import HLEDatabaseLoader

class HumanQuizApp:
    def __init__(self):
        # Initialize database-backed HLE loader (to populate DB once)
        self.db_loader = HLEDatabaseLoader()
        self.results_file = "data/human_benchmark_results.json"
        self.load_results()
        # Track dataset readiness and prime DB so filters work
        self.dataset_ready = False
        self.questions = []
        self._load_questions_init()
        # API endpoint for decoupled question serving
        self.api_base_url = os.environ.get("HLE_API_URL", "http://localhost:8000")
        self.api_key = os.environ.get("HLE_API_KEY")

    def _api_headers(self):
        headers = {}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        return headers
    
    def _load_questions_init(self):
        """Load HLE dataset into the local database during initialization (no Streamlit UI)"""
        if self.dataset_ready:
            return
        success = self.db_loader.load_dataset_to_db()
        if success:
            self.dataset_ready = True
            # Mark as "loaded" for legacy gates in UI
            self.questions = ["db"]
            print("✅ HLE dataset loaded into local database!")
        else:
            print("❌ Failed to load HLE dataset into database.")
            self.questions = []
    
    def _load_questions(self):
        """Ensure HLE dataset is loaded into the local database (with UI)"""
        if self.dataset_ready:
            return
        with st.spinner("Loading HLE dataset into local database..."):
            if self.db_loader.load_dataset_to_db():
                self.dataset_ready = True
                self.questions = ["db"]
                st.success("✅ HLE dataset loaded into local database!")
            else:
                st.error("❌ Failed to load HLE dataset. Please check your Hugging Face access token.")
                self.questions = []
    
    def load_results(self):
        """Load existing results from file"""
        if os.path.exists(self.results_file):
            with open(self.results_file, 'r') as f:
                self.results = json.load(f)
        else:
            self.results = []
    
    def save_results(self):
        """Save results to file"""
        with open(self.results_file, 'w') as f:
            json.dump(self.results, f, indent=2)
    
    def get_random_questions(self, num_questions: int = 5, subject: Optional[str] = None, difficulty: Optional[str] = None, question_type: Optional[str] = None) -> List[Dict]:
        """Get random questions for the quiz with optional filtering (from DB)"""
        if not self.dataset_ready:
            self._load_questions()
        return self.db_loader.get_random_questions(num_questions, subject, difficulty, question_type)
    
    def calculate_score(self, answers: Dict, questions: List[Dict]) -> Tuple[int, List[Dict]]:
        """Calculate score and return detailed results"""
        correct = 0
        detailed_results = []
        
        for question in questions:
            q_id = question['id']
            user_answer = answers.get(q_id, '').strip().lower()
            correct_answer = question['answer'].strip().lower()
            
            # Flexible matching (exact match or contains)
            is_correct = (user_answer == correct_answer or 
                         correct_answer in user_answer or 
                         user_answer in correct_answer)
            
            if is_correct:
                correct += 1
            
            detailed_results.append({
                'question_id': q_id,
                'question': question['question'],
                'user_answer': answers.get(q_id, ''),
                'correct_answer': question['answer'],
                'is_correct': is_correct,
                'subject': question['subject'],
                'difficulty': question['difficulty'],
                'explanation': question['explanation']
            })
        
        return correct, detailed_results
    
    def run_quiz(self, num_questions: int = 5) -> Dict:
        """Run the quiz and return results"""
        st.title("🧠 Humanity's Last Exam - Human Benchmark")
        st.markdown("Test your knowledge across various academic subjects!")
        
        # Show dataset statistics (via API where possible)
        if self.dataset_ready:
            try:
                r = requests.get(f"{self.api_base_url}/stats", timeout=5, headers=self._api_headers())
                r.raise_for_status()
                stats = r.json()
            except Exception:
                stats = self.db_loader.get_stats()
            st.info(f"📊 Dataset: {stats['total_questions']} questions")
            
            # Show available categories
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Subjects", len(stats['subjects']))
                if stats['subjects']:
                    st.caption(f"Available: {', '.join(stats['subjects'])}")
            with col2:
                st.metric("Difficulties", len(stats['difficulties']))
                if stats['difficulties']:
                    st.caption(f"Available: {', '.join(stats['difficulties'])}")
            with col3:
                st.metric("Question Types", len(stats.get('question_types', [])))
                if stats.get('question_types'):
                    st.caption(f"Available: {', '.join(stats['question_types'])}")
        else:
            st.info("📊 Dataset: Click 'Start New Quiz' to load the HLE dataset into the local database")
        
        # Quiz configuration
        st.subheader("🎯 Quiz Configuration")
        
        # Initialize filter variables
        subject_filter = "All"
        difficulty_filter = "All"
        question_type_filter = "All"
        
        # Filtering options
        col1, col2, col3 = st.columns(3)
        with col1:
            if self.dataset_ready:
                try:
                    r = requests.get(f"{self.api_base_url}/subjects", timeout=5, headers=self._api_headers())
                    r.raise_for_status()
                    subjects = r.json()
                except Exception:
                    subjects = self.db_loader.get_subjects()
                subject_filter = st.selectbox("Subject (optional):", ["All"] + subjects)
            else:
                subject_filter = st.selectbox("Subject (optional):", ["All"])
        with col2:
            if self.dataset_ready:
                try:
                    r = requests.get(f"{self.api_base_url}/difficulties", timeout=5, headers=self._api_headers())
                    r.raise_for_status()
                    difficulties = r.json()
                except Exception:
                    difficulties = self.db_loader.get_difficulties()
                difficulty_filter = st.selectbox("Difficulty (optional):", ["All"] + difficulties)
            else:
                difficulty_filter = st.selectbox("Difficulty (optional):", ["All"])
        with col3:
            if self.dataset_ready:
                try:
                    r = requests.get(f"{self.api_base_url}/question_types", timeout=5, headers=self._api_headers())
                    r.raise_for_status()
                    question_types = r.json()
                except Exception:
                    question_types = self.db_loader.get_question_types()
                question_type_filter = st.selectbox("Question Type (optional):", ["All"] + question_types)
            else:
                question_type_filter = st.selectbox("Question Type (optional):", ["All"])
        
        # Mode selection
        st.markdown("---")
        adaptive_mode = st.toggle("Adaptive mode (serves one question at a time)", value=False)

        # Start quiz button(s)
        col1, col2 = st.columns(2)
        with col1:
            if not adaptive_mode:
                num_questions = st.selectbox("Number of questions:", [3, 5, 10, 15], index=1)
            else:
                num_questions = None
        with col2:
            if st.button("🎯 Start New Quiz"):
                # Ensure dataset is loaded on demand
                if not self.dataset_ready:
                    self._load_questions()
                
                st.session_state.quiz_started = True
                subject = None if subject_filter == "All" else subject_filter
                difficulty = None if difficulty_filter == "All" else difficulty_filter
                question_type = None if question_type_filter == "All" else question_type_filter

                if adaptive_mode:
                    # Initialize adaptive session
                    st.session_state.adaptive = {
                        'session_id': uuid.uuid4().hex,
                        'subject': subject,
                        'difficulty': difficulty,
                        'question_type': question_type,
                        'history': [],  # each: {id, user_answer, correct}
                        'served_count': 0,
                        'current_question': None,
                    }
                    # Fetch first adaptive question
                    try:
                        payload = {
                            'session_id': st.session_state.adaptive['session_id'],
                            'subject': subject,
                            'difficulty': difficulty,
                            'question_type': question_type,
                        }
                        r = requests.post(f"{self.api_base_url}/adaptive/next", json=payload, headers=self._api_headers(), timeout=10)
                        r.raise_for_status()
                        data = r.json()
                        st.session_state.adaptive['current_question'] = data['question']
                        st.session_state.adaptive['served_count'] = data.get('served_count', 0)
                    except Exception:
                        st.error("Adaptive API unavailable. Falling back to non-adaptive mode.")
                        st.session_state.quiz_started = False
                    st.session_state.start_time = time.time()
                    st.rerun()
                else:
                    # Non-adaptive: prefetch N questions
                    pulled = []
                    for _ in range(num_questions):
                        try:
                            params = {}
                            if subject: params["subject"] = subject
                            if difficulty: params["difficulty"] = difficulty
                            if question_type: params["question_type"] = question_type
                            r = requests.get(f"{self.api_base_url}/question", params=params, timeout=10, headers=self._api_headers())
                            if r.status_code == 404:
                                break
                            r.raise_for_status()
                            pulled.append(r.json())
                        except Exception:
                            break
                    if not pulled:
                        # Fallback to DB if API unavailable
                        pulled = self.get_random_questions(num_questions, subject, difficulty, question_type)
                    st.session_state.questions = pulled
                    st.session_state.start_time = time.time()
                    st.rerun()
        
        # Check if quiz is started
        if not st.session_state.get('quiz_started', False):
            st.info("Click 'Start New Quiz' to begin!")
            return None
        
        # Display adaptive or non-adaptive flow
        if adaptive_mode and st.session_state.get('adaptive'):
            st.markdown("---")
            state = st.session_state.adaptive
            q = state.get('current_question')
            if not q:
                st.info("No question available.")
                return None
            st.subheader(f"Adaptive Quiz (served {state.get('served_count', 0)})")
            st.markdown(f"**Question:** {q['question']}")
            question_type = q.get('question_type', 'Unknown')
            st.markdown(f"*Subject: {q['subject']} | Difficulty: {q['difficulty']} | Type: {question_type}*")

            user_answer = st.text_input("Your answer:", key=f"adaptive_{q['id']}")
            cols = st.columns(2)
            with cols[0]:
                if st.button("➡️ Submit answer and get next"):
                    # Judge locally
                    is_correct = False
                    if user_answer.strip():
                        a = user_answer.strip().lower()
                        gt = q['answer'].strip().lower()
                        is_correct = (a == gt or gt in a or a in gt)
                    state['history'].append({'id': q['id'], 'user_answer': user_answer, 'is_correct': is_correct})
                    # Request next
                    try:
                        payload = {
                            'session_id': state['session_id'],
                            'subject': state['subject'],
                            'difficulty': state['difficulty'],
                            'question_type': state['question_type'],
                            'answered_correctly': is_correct,
                        }
                        r = requests.post(f"{self.api_base_url}/adaptive/next", json=payload, headers=self._api_headers(), timeout=10)
                        if r.status_code == 404:
                            st.success("No more questions available for the selected filters.")
                            st.session_state.quiz_started = False
                            st.rerun()
                        r.raise_for_status()
                        data = r.json()
                        state['current_question'] = data['question']
                        state['served_count'] = data.get('served_count', state.get('served_count', 0))
                        st.rerun()
                    except Exception:
                        st.error("Failed to fetch next adaptive question.")
            with cols[1]:
                if st.button("🛑 End adaptive session"):
                    # Summarize adaptive session
                    total = len(state['history'])
                    correct = sum(1 for h in state['history'] if h['is_correct'])
                    duration = time.time() - st.session_state.start_time
                    accuracy = (correct / total) * 100 if total else 0.0
                    # Build fake questions for detailed results compatibility
                    detailed = []
                    for h in state['history']:
                        detailed.append({
                            'question_id': h['id'],
                            'question': '',
                            'user_answer': h['user_answer'],
                            'correct_answer': '',
                            'is_correct': h['is_correct'],
                            'subject': state.get('subject') or 'All',
                            'difficulty': state.get('difficulty') or 'All',
                            'explanation': ''
                        })
                    result = {
                        'timestamp': datetime.now().isoformat(),
                        'duration_seconds': duration,
                        'total_questions': total,
                        'correct_answers': correct,
                        'accuracy_percentage': accuracy,
                        'detailed_results': detailed,
                    }
                    self.results.append(result)
                    self.save_results()
                    self.display_results(result, detailed)
                    st.session_state.quiz_started = False
                    st.rerun()
            return None

        # Non-adaptive flow
        questions = st.session_state.get('questions', [])
        answers = {}
        
        st.markdown("---")
        st.subheader(f"Quiz ({len(questions)} questions)")
        
        for i, question in enumerate(questions, 1):
            st.markdown(f"**Question {i}:** {question['question']}")
            question_type = question.get('question_type', 'Unknown')
            st.markdown(f"*Subject: {question['subject']} | Difficulty: {question['difficulty']} | Type: {question_type}*")
            
            answer = st.text_input(f"Your answer:", key=f"q_{question['id']}")
            answers[question['id']] = answer
            
            st.markdown("---")
        
        if st.button("📝 Submit Quiz"):
            if all(answers.values()):
                end_time = time.time()
                duration = end_time - st.session_state.start_time
                
                score, detailed_results = self.calculate_score(answers, questions)
                accuracy = (score / len(questions)) * 100
                
                result = {
                    'timestamp': datetime.now().isoformat(),
                    'duration_seconds': duration,
                    'total_questions': len(questions),
                    'correct_answers': score,
                    'accuracy_percentage': accuracy,
                    'detailed_results': detailed_results
                }
                
                self.results.append(result)
                self.save_results()
                
                self.display_results(result, detailed_results)
                
                st.session_state.quiz_started = False
                st.rerun()
            else:
                st.error("Please answer all questions before submitting!")
        
        return None
    
    def display_results(self, result: Dict, detailed_results: List[Dict]):
        """Display quiz results"""
        st.success("🎉 Quiz completed!")
        
        # Score summary
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Score", f"{result['correct_answers']}/{result['total_questions']}")
        with col2:
            st.metric("Accuracy", f"{result['accuracy_percentage']:.1f}%")
        with col3:
            st.metric("Time", f"{result['duration_seconds']:.1f}s")
        
        # Detailed results
        st.subheader("📊 Detailed Results")
        for i, detail in enumerate(detailed_results, 1):
            with st.expander(f"Question {i}: {detail['question'][:50]}..."):
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown(f"**Your Answer:** {detail['user_answer']}")
                    st.markdown(f"**Correct Answer:** {detail['correct_answer']}")
                with col2:
                    if detail['is_correct']:
                        st.success("✅ Correct!")
                    else:
                        st.error("❌ Incorrect")
                
                st.markdown(f"**Subject:** {detail['subject']}")
                st.markdown(f"**Difficulty:** {detail['difficulty']}")
                st.markdown(f"**Explanation:** {detail['explanation']}")
    
    def show_analytics(self):
        """Show analytics dashboard"""
        st.title("📈 Human Benchmark Analytics")
        
        # Show dataset information
        if self.dataset_ready:
            st.subheader("📊 Dataset Information")
            stats = self.db_loader.get_stats()
            
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Total Questions", stats['total_questions'])
            with col2:
                st.metric("Subjects", len(stats['subjects']))
            with col3:
                st.metric("Difficulty Levels", len(stats['difficulties']))
            with col4:
                st.metric("Question Types", len(stats.get('question_types', [])))
            
            # Show subject distribution
            if stats['subject_counts']:
                st.markdown("**Subject Distribution:**")
                subject_df = pd.DataFrame(list(stats['subject_counts'].items()), columns=['Subject', 'Count'])
                fig = px.pie(subject_df, values='Count', names='Subject', title='Questions by Subject')
                st.plotly_chart(fig)
            
            # Show question type distribution
            if stats.get('question_type_counts'):
                st.markdown("**Question Type Distribution:**")
                type_df = pd.DataFrame(list(stats['question_type_counts'].items()), columns=['Question Type', 'Count'])
                fig = px.pie(type_df, values='Count', names='Question Type', title='Questions by Type')
                st.plotly_chart(fig)
        
        if not self.results:
            st.info("No quiz results yet. Take a quiz to see analytics!")
            return
        
        # Convert results to DataFrame
        df = pd.DataFrame(self.results)
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        
        # Overall statistics
        st.subheader("📊 Overall Statistics")
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric("Total Quizzes", len(df))
        with col2:
            st.metric("Average Accuracy", f"{df['accuracy_percentage'].mean():.1f}%")
        with col3:
            st.metric("Best Score", f"{df['accuracy_percentage'].max():.1f}%")
        with col4:
            st.metric("Average Time", f"{df['duration_seconds'].mean():.1f}s")
        
        # Performance over time
        st.subheader("📈 Performance Over Time")
        fig = px.line(df, x='timestamp', y='accuracy_percentage', 
                     title='Accuracy Over Time',
                     labels={'accuracy_percentage': 'Accuracy (%)', 'timestamp': 'Date'})
        st.plotly_chart(fig)
        
        # Subject performance
        st.subheader("📚 Performance by Subject")
        subject_data = []
        for result in self.results:
            for detail in result['detailed_results']:
                subject_data.append({
                    'subject': detail['subject'],
                    'is_correct': detail['is_correct'],
                    'difficulty': detail['difficulty']
                })
        
        if subject_data:
            subject_df = pd.DataFrame(subject_data)
            subject_performance = subject_df.groupby('subject')['is_correct'].agg(['mean', 'count']).reset_index()
            subject_performance.columns = ['Subject', 'Accuracy', 'Questions']
            subject_performance['Accuracy'] = subject_performance['Accuracy'] * 100
            
            fig = px.bar(subject_performance, x='Subject', y='Accuracy',
                        title='Accuracy by Subject',
                        labels={'Accuracy': 'Accuracy (%)'})
            st.plotly_chart(fig)
        
        # Difficulty analysis
        st.subheader("🎯 Performance by Difficulty")
        difficulty_data = []
        for result in self.results:
            for detail in result['detailed_results']:
                difficulty_data.append({
                    'difficulty': detail['difficulty'],
                    'is_correct': detail['is_correct']
                })
        
        if difficulty_data:
            difficulty_df = pd.DataFrame(difficulty_data)
            difficulty_performance = difficulty_df.groupby('difficulty')['is_correct'].agg(['mean', 'count']).reset_index()
            difficulty_performance.columns = ['Difficulty', 'Accuracy', 'Questions']
            difficulty_performance['Accuracy'] = difficulty_performance['Accuracy'] * 100
            
            fig = px.bar(difficulty_performance, x='Difficulty', y='Accuracy',
                        title='Accuracy by Difficulty Level',
                        labels={'Accuracy': 'Accuracy (%)'})
            st.plotly_chart(fig)
        
        # Recent results table
        st.subheader("📋 Recent Quiz Results")
        recent_df = df[['timestamp', 'total_questions', 'correct_answers', 'accuracy_percentage', 'duration_seconds']].tail(10)
        recent_df['timestamp'] = recent_df['timestamp'].dt.strftime('%Y-%m-%d %H:%M')
        recent_df.columns = ['Date', 'Questions', 'Correct', 'Accuracy (%)', 'Time (s)']
        st.dataframe(recent_df, use_container_width=True)

def main():
    st.set_page_config(
        page_title="Humanity's Last Exam - Human Benchmark",
        page_icon="🧠",
        layout="wide"
    )
    
    # Initialize app
    app = HumanQuizApp()
    
    # Sidebar navigation
    st.sidebar.title("🧠 HLE Human Benchmark")
    page = st.sidebar.selectbox(
        "Choose a page:",
        ["Take Quiz", "Analytics", "About"]
    )
    
    if page == "Take Quiz":
        app.run_quiz()
    elif page == "Analytics":
        app.show_analytics()
    elif page == "About":
        st.title("About Humanity's Last Exam")
        st.markdown("""
        ## What is HLE?
        
        **Humanity's Last Exam (HLE)** is a multi-modal benchmark at the frontier of human knowledge, 
        designed to test comprehensive understanding across dozens of academic subjects.
        
        ## This App
        
        This application adapts the HLE dataset to benchmark **human performance** instead of AI models.
        It provides:
        
        - 📝 Interactive quizzes across multiple subjects
        - 📊 Detailed performance analytics
        - 🎯 Difficulty-based analysis
        - 📈 Progress tracking over time
        
        ## Subjects Covered
        
        - Mathematics
        - Physics
        - Chemistry
        - Biology
        - History
        - Literature
        - Geography
        - And many more...
        
        ## How to Use
        
        1. **Take Quiz**: Start a new quiz with your preferred number of questions
        2. **Analytics**: View your performance statistics and trends
        3. **Track Progress**: Monitor your improvement over time
        
        ## Dataset
        
        The full HLE dataset contains 2,500 questions and is available on Hugging Face at `cais/hle`.
        This app uses a sample of questions for demonstration purposes.
        
        ---
        
        *Developed based on the Humanity's Last Exam benchmark by the Center for AI Safety*
        """)

if __name__ == "__main__":
    main()
