from gtts import gTTS
import os
import time

def say(text, filename="temp_speech.mp3", language='en'):
    """
    Speaks text using British English with a clean OS command that waits for completion.
    """
    if not text:
        return

    print(f"TTS: {text}")

    try:
        if language == 'en':
            # Changed 'co.in' to 'co.uk' for British accent
            tts = gTTS(text=text, lang='en', tld='co.uk', slow=False)
        else:
            tts = gTTS(text=text, lang=language, slow=False)
        
        tts.save(filename)

        # The cleanest hardware fix for Raspberry Pi audio clipping:
        # 1. Play the file using 'play' (sox) or 'mpg123'
        # 2. Add a tiny sleep BEFORE we delete the file to ensure the audio buffer empties.
        
        # We use os.system, which blocks Python until the command finishes.
        os.system(f"mpg123 -q {filename}") 
        
        # Give the audio driver 0.5 seconds to close out the sound before moving on
        time.sleep(0.5)

        if os.path.exists(filename):
            os.remove(filename)
        
    except Exception as e:
        print(f"❌ Audio Error: {e}")

if __name__ == "__main__":
    say("Hello from Cognitive Labot. I am speaking in a British accent.")
    time.sleep(1)
    say("R 1 is in series with R 2.")
