"""Helper for running agent tools in a subprocess (avoids GPU context clash)."""
import sys, os, json
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

def cmd_analyze_audio():
    """Usage: python agent_helper.py analyze_audio <audio_dir>
    Prints the analysis result to stdout as JSON."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from agent.tools import analyze_training_audio
    audio_dir = sys.argv[2]
    result = analyze_training_audio.invoke({"audio_dir": audio_dir})
    print(json.dumps({"success": True, "result": result}, ensure_ascii=False))

def cmd_get_loss():
    """Usage: python agent_helper.py get_loss <exp_name>
    Prints the loss analysis to stdout as JSON."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from agent.tools import get_training_loss
    exp_name = sys.argv[2]
    result = get_training_loss.invoke({"exp_name": exp_name})
    print(json.dumps({"success": True, "result": result}, ensure_ascii=False))

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"success": False, "error": "No command"}))
        sys.exit(1)
    cmd = sys.argv[1]
    try:
        if cmd == "analyze_audio":
            cmd_analyze_audio()
        elif cmd == "get_loss":
            cmd_get_loss()
        else:
            print(json.dumps({"success": False, "error": f"Unknown command: {cmd}"}))
            sys.exit(1)
    except Exception as e:
        print(json.dumps({"success": False, "error": str(e)}, ensure_ascii=False))
        sys.exit(1)
