import os
import subprocess
import sys

def launch_cnc():
    # Commands to run in the terminal. 
    # 'exec bash' ensures the terminal stays open even if the command stops or fails.
    script_dir = os.path.dirname(os.path.abspath(__file__))
    cnc_command = f'cd "{script_dir}" && python3 cnc_control.py; exec bash'
    
    terminals = ['lxterminal', 'gnome-terminal', 'konsole', 'xfce4-terminal', 'xterm']
    
    terminal_emulator = None
    for term in terminals:
        if subprocess.run(['which', term], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
            terminal_emulator = term
            break
            
    if not terminal_emulator:
        print("Error: Could not find a suitable terminal emulator (lxterminal, gnome-terminal, xterm, etc) installed.")
        sys.exit(1)
        
    print(f"Launching CNC control using: {terminal_emulator}...")
    
    try:
        if terminal_emulator == 'lxterminal':
            subprocess.Popen(['lxterminal', '-e', f'bash -c "{cnc_command}"'])
        elif terminal_emulator == 'gnome-terminal':
            subprocess.Popen(['gnome-terminal', '--', 'bash', '-c', cnc_command])
        elif terminal_emulator == 'xterm':
            subprocess.Popen(['xterm', '-e', f'bash -c "{cnc_command}"'])
        elif terminal_emulator == 'konsole':
            subprocess.Popen(['konsole', '-e', 'bash', '-c', cnc_command])
        elif terminal_emulator == 'xfce4-terminal':
            subprocess.Popen(['xfce4-terminal', '-e', f'bash -c "{cnc_command}"'])
            
        print("Success! CNC Control terminal should now be open.")
    except Exception as e:
        print(f"Failed to launch terminal: {e}")

if __name__ == "__main__":
    launch_cnc()
