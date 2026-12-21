import sounddevice as sd
from openwakeword.model import Model

model = Model(wakeword_models=["hey_mycroft"], inference_framework="onnx")
with sd.InputStream(samplerate=16000, channels=1, dtype="int16", blocksize=1280) as stream:
    print("Say 'Hey Mycroft'... Ctrl+C to stop")
    while True:
        data, _ = stream.read(1280)
        score = max(model.predict(data[:, 0]).values())
        if score > 0.1:
            print(f"{score:.2f}", "<-- HIT" if score >= 0.5 else "")