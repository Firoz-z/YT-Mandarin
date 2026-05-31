import asyncio
import edge_tts

# Mandarin voices: zh-CN-XiaoxiaoNeural (female), zh-CN-YunxiNeural (male)
VOICE_ZH = "zh-CN-XiaoxiaoNeural"
VOICE_EN = "en-US-AriaNeural"


async def _speak(text: str, path: str, voice: str, rate: str = "+0%") -> None:
    await edge_tts.Communicate(text, voice, rate=rate).save(path)


def generate_speech(text: str, path: str, rate: str = "+0%",
                    lang: str = "zh") -> None:
    voice = VOICE_ZH if lang == "zh" else VOICE_EN
    asyncio.run(_speak(text, path, voice, rate))
