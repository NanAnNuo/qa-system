import os
import json
import time
import base64
import requests
import pygame
import speech_recognition as sr
from io import BytesIO
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()


class SpeechManager:
    def __init__(self):
        """初始化语音管理器，支持语音识别和合成"""
        # 获取百度API密钥
        self.baidu_api_key = os.getenv("BAIDU_API_KEY")
        self.baidu_secret_key = os.getenv("BAIDU_SECRET_KEY")

        # 验证API密钥
        if not self.baidu_api_key or not self.baidu_secret_key:
            raise ValueError("百度语音API密钥未配置，请检查.env文件")

        # 初始化语音识别器
        self.recognizer = sr.Recognizer()

        # 初始化pygame音频播放器
        pygame.mixer.init()

        # 百度API访问令牌（有效期30天）
        self.access_token = None
        self.token_expires_at = 0

        # 播放控制标志
        self.stop_flag = False
        self.play_flag = True

        # 默认发音人（度逍遥-情感男声）
        self.default_person = 3

        # 调试标志
        self.debug = False

        # 状态变量
        self.status = "idle"
        # 支持的语言代码映射
        self.language_map = {
            "zh-CN": "zh",
            "zh": "zh",
            "en-US": "en",
            "en": "en",
            "ja": "jp",
            "ko": "kor",
            "fr": "fra",
            "de": "de",
            "es": "spa"
        }

        # 获取初始令牌
        self.get_baidu_token()

        # 检查speech_recognition是否支持recognize_baidu
        self.use_native_baidu = hasattr(self.recognizer, 'recognize_baidu')
        if self.debug:
            print(f"speech_recognition原生百度支持: {self.use_native_baidu}")

    def get_baidu_token(self):
        """获取百度语音API访问令牌"""
        # 如果令牌未过期，直接返回
        if self.access_token and time.time() < self.token_expires_at - 86400:
            return self.access_token

        # 百度API令牌获取URL
        url = f"https://aip.baidubce.com/oauth/2.0/token?grant_type=client_credentials&client_id={self.baidu_api_key}&client_secret={self.baidu_secret_key}"

        try:
            response = requests.post(url, timeout=10)
            result = json.loads(response.text)

            if "access_token" in result:
                self.access_token = result["access_token"]
                self.token_expires_at = time.time() + result.get("expires_in", 2592000)
                if self.debug:
                    print(f"百度令牌获取成功，有效期至: {time.ctime(self.token_expires_at)}")
                return self.access_token
            else:
                error_msg = result.get("error_description", "未知错误")
                raise RuntimeError(f"获取百度令牌失败: {error_msg}")
        except Exception as e:
            if self.debug:
                print(f"获取百度令牌网络请求失败: {str(e)}")
            raise RuntimeError(f"网络请求失败: {str(e)}")

    def recognize_speech(self, language="zh-CN"):
        """从麦克风捕获语音并转换为文本（修复语言参数错误）"""
        self.get_baidu_token()

        # 验证并转换语言参数
        normalized_language = self._normalize_language(language)
        if self.debug:
            print(f"原始语言参数: {language}, 标准化后: {normalized_language}")

        # 创建局部麦克风实例，避免上下文冲突
        microphone = sr.Microphone()

        try:
            with microphone as source:
                self.status = "adjusting"
                self.recognizer.adjust_for_ambient_noise(source, duration=0.5)

                self.status = "listening"
                audio = self.recognizer.listen(
                    source,
                    timeout=5,
                    phrase_time_limit=10
                )

                self.status = "recognizing"

                # 尝试使用原生recognize_baidu方法
                if self.use_native_baidu:
                    try:
                        native_language = "zh-CN" if normalized_language == "zh" else normalized_language
                        return self.recognizer.recognize_baidu(
                            audio,
                            key=self.baidu_api_key,
                            secretkey=self.baidu_secret_key,
                            language=native_language
                        )
                    except Exception as e:
                        if self.debug:
                            print(f"原生百度识别失败，使用备用方法: {str(e)}")

                # 备用方法：直接调用百度语音识别API
                return self._baidu_speech_recognition(audio, normalized_language)

        except sr.WaitTimeoutError:
            self.status = "idle"
            return "语音输入超时，请重试"
        except sr.UnknownValueError:
            self.status = "idle"
            return "无法识别语音，请重试"
        except sr.RequestError as e:
            self.status = "idle"
            return f"语音识别服务出错: {str(e)}"
        except Exception as e:
            self.status = "idle"
            return f"语音识别异常: {str(e)}"

    def _normalize_language(self, language):
        """标准化语言参数，确保符合百度API要求"""
        # 处理空值
        if not language:
            return "zh"

        # 从映射表查找
        language = language.lower()
        if language in self.language_map:
            return self.language_map[language]

        # 提取主语言代码
        main_lang = language.split('-')[0]
        if main_lang in self.language_map:
            return self.language_map[main_lang]

        # 默认返回中文
        return "zh"

    def _baidu_speech_recognition(self, audio, language="zh"):
        """直接调用百度语音识别API（修复语言参数错误）"""
        # 将音频转换为百度API要求的格式（PCM 16k 16bit 单声道）
        wav_data = audio.get_wav_data(convert_rate=16000, convert_width=2)

        # 音频数据base64编码
        audio_base64 = base64.b64encode(wav_data).decode("utf-8")

        # 百度语音识别API参数（修复lan参数错误）
        url = f"https://vop.baidu.com/server_api"
        headers = {"Content-Type": "application/json"}
        data = {
            "format": "wav",
            "rate": 16000,
            "channel": 1,
            "cuid": "qa_system",
            "token": self.access_token,
            "lan": language,
            "speech": audio_base64,
            "len": len(wav_data)
        }

        try:
            response = requests.post(url, json=data, headers=headers, timeout=10)
            result = json.loads(response.text)

            if self.debug:
                print(f"百度API响应: {result}")

            if result.get("err_no") == 0:
                return result.get("result", [""])[0]
            else:
                error_msg = result.get("err_msg", "语音识别失败")
                error_code = result.get("err_no", -1)

                # 特定错误处理
                if error_code == 3300:
                    return f"识别失败: 参数错误（语言代码:{language}），请检查语言设置"
                elif error_code == 3301:
                    return "识别失败: 音频质量太差"
                elif error_code == 3302:
                    return "识别失败: 未检测到语音"
                else:
                    return f"识别失败: {error_msg}（错误码:{error_code}）"
        except Exception as e:
            return f"API调用失败: {str(e)}"

    def synthesize_speech(self, text, speed=5, pitch=5, volume=5, person=None):
        """文本转语音合成"""
        self.get_baidu_token()
        self.stop_flag = False

        person = person or self.default_person

        # 百度语音合成API端点
        url = (f"https://tsn.baidu.com/text2audio?lan=zh&ctp=1&cuid=qa_system&tok={self.access_token}"
               f"&tex={requests.utils.quote(text)}&vol={volume}&per={person}&spd={speed}&pit={pitch}&aue=6")

        try:
            response = requests.get(url, stream=True, timeout=10)

            content_type = response.headers.get("Content-Type", "")
            if "audio/" not in content_type:
                error_info = response.text
                return f"语音合成失败: {error_info}"

            audio_data = BytesIO(response.content)
            pygame.mixer.music.load(audio_data)
            pygame.mixer.music.play()

            self.status = "speaking"
            while pygame.mixer.music.get_busy() and not self.stop_flag and self.play_flag:
                time.sleep(0.1)

            self.status = "idle"
            return True
        except pygame.error as e:
            return f"音频播放失败: {str(e)}"
        except Exception as e:
            return f"语音合成错误: {str(e)}"

    def stop_playback(self):
        """立即停止当前语音播放"""
        self.stop_flag = True
        if pygame.mixer.music.get_busy():
            pygame.mixer.music.stop()
        self.status = "idle"

    def set_default_person(self, person_id):
        """设置默认发音人"""
        valid_persons = [0, 1, 3, 4, 5, 103]
        if person_id in valid_persons:
            self.default_person = person_id
            return True
        return False

    def __del__(self):
        """析构函数，安全清理资源"""
        if hasattr(self, 'debug') and self.debug:
            print("语音管理器正在清理资源...")

        if hasattr(self, 'status'):
            self.status = "closed"
        pygame.mixer.quit()

    def enable_debug(self, enable=True):
        """启用/禁用调试模式"""
        self.debug = enable
        return self.debug