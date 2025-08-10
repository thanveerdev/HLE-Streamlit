#!/usr/bin/env python3
"""
Simple launcher for the Humanity's Last Exam Human Benchmarking Quiz App
"""

import subprocess
import sys
import os

def main():
    print("🧠 Humanity's Last Exam - Human Benchmarking Quiz")
    print("=" * 50)
    print("Starting the quiz application...")
    print("The app will open in your default web browser.")
    print("If it doesn't open automatically, go to: http://localhost:8501")
    print("\nPress Ctrl+C to stop the server.")
    print("-" * 50)
    
    try:
        # Run the Streamlit app
        subprocess.run([sys.executable, "-m", "streamlit", "run", "app/human_quiz_app.py"], check=True)
    except KeyboardInterrupt:
        print("\n\n👋 Quiz app stopped. Thanks for using HLE Human Benchmark!")
    except FileNotFoundError:
        print("❌ Error: Could not find human_quiz_app.py")
        print("Make sure you're in the correct directory.")
    except subprocess.CalledProcessError as e:
        print(f"❌ Error running the app: {e}")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")

if __name__ == "__main__":
    main()
