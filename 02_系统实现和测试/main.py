# -*- coding: utf-8 -*-
import sys
import threading
from datetime import datetime

from PyQt5.QtWidgets import (QApplication, QMainWindow, QComboBox,
                             QRadioButton, QHBoxLayout, QWidget)
from PyQt5.QtCore import Qt, pyqtSignal, QObject, QTimer
from PyQt5.QtGui import QTextCursor

from main_window import Ui_MainWindow
from dialog_history import DialogHistory
from llm_api import TongyiQianwenAPI
from speech_manager import SpeechManager
from hr_chatbot import HRChatbot


# 信号发射器类，用于跨线程通信
class SignalEmitter(QObject):
    update_ui_signal = pyqtSignal(str)
    update_status_signal = pyqtSignal(str)
    restore_buttons_signal = pyqtSignal()
    update_input_signal = pyqtSignal(str)
    restore_voice_button_signal = pyqtSignal()


class MainWindow(QMainWindow, Ui_MainWindow):
    """智能问答系统主窗口"""

    # 常量定义
    WINDOW_TITLE = "智能问答系统"
    WINDOW_SIZE = (1000, 700)
    MIN_WINDOW_SIZE = (800, 600)
    DEFAULT_VOICE_ID = 3
    MODEL_PATH = "D:/models/all-MiniLM-L6-v2"  # 本地模型路径

    def __init__(self):
        super().__init__()

        self.setVisible(False)

        self.setupUi(self)

        # 初始化信号发射器
        self.signal_emitter = SignalEmitter()

        # 连接信号与槽函数
        self._connect_signals()

        # 初始化属性
        self._init_attributes()

        # 设置窗口属性
        self._setup_window_properties()

        # 添加HR角色切换UI
        self._init_hr_mode_ui()



        # 延迟初始化非关键组件，提高启动速度
        QTimer.singleShot(100, self.delayed_initialization)

    def _connect_signals(self):
        """连接信号与槽函数"""
        self.signal_emitter.update_ui_signal.connect(self._update_ui_slot)
        self.signal_emitter.update_status_signal.connect(self.status_label.setText)
        self.signal_emitter.restore_buttons_signal.connect(self._restore_buttons_state)
        self.signal_emitter.update_input_signal.connect(self.input_edit.setPlainText)
        self.signal_emitter.restore_voice_button_signal.connect(self._restore_voice_button)

    def _init_attributes(self):
        """初始化实例属性"""
        self.answer_queue = []
        self.is_ui_ready = False
        self.speech_manager = None
        self.llm_api = None
        self.history_manager = DialogHistory()
        self.tts_enabled = True
        self.recording_cancelled = False
        self.current_recording_thread = None
        self.dark_mode = False
        self.current_role = "normal"

        # HR功能相关初始化
        self.hr_chatbot = None

        # 音色选择相关属性
        self.voice_combo = None

    def _setup_window_properties(self):
        """设置窗口属性"""
        self.setWindowTitle(self.WINDOW_TITLE)
        self.resize(*self.WINDOW_SIZE)
        self.setMinimumSize(*self.MIN_WINDOW_SIZE)

    def _init_hr_mode_ui(self):
        """初始化HR模式UI组件"""
        # 添加角色切换按钮
        self.role_group = QRadioButton("HR角色")
        self.normal_group = QRadioButton("普通模式")
        self.normal_group.setChecked(True)

        # 创建水平布局放置角色切换按钮
        role_layout = QHBoxLayout()
        role_layout.addWidget(self.normal_group)
        role_layout.addWidget(self.role_group)

        # 将角色切换按钮添加到输入区域
        if hasattr(self, 'input_widget') and self.input_widget.layout():
            input_layout = self.input_widget.layout()
            input_layout.insertLayout(0, role_layout)
        else:
            temp_widget = QWidget()
            temp_layout = QHBoxLayout(temp_widget)
            temp_layout.addLayout(role_layout)
            self.centralWidget().layout().addWidget(temp_widget)

    def delayed_initialization(self):
        """延迟初始化非关键组件"""
        # 初始化LLM API客户端
        self._init_llm_api()

        # 初始化语音管理器
        self._init_speech_manager()

        # 添加音色选择组件
        self._add_voice_selector()

        # 初始化HR聊天机器人（带本地模型）
        self._init_hr_chatbot()

        # 加载历史记录
        self.load_dialog_history()

        # 绑定信号与槽
        self._bind_events()

        # UI初始化完成
        self.is_ui_ready = True
        self.process_answer_queue()

        # 显示窗口
        self.setVisible(True)

    def _bind_events(self):
        """绑定事件处理函数"""
        self.send_btn.clicked.connect(self.handle_send)
        self.clear_btn.clicked.connect(self.clear_dialog_history)
        self.voice_btn.clicked.connect(self.toggle_voice_recording)
        self.tts_btn.clicked.connect(self.toggle_tts)
        self.role_group.toggled.connect(self.on_role_changed)

    def _init_hr_chatbot(self):
        """初始化HR聊天机器人（带本地模型）"""
        try:
            # 初始化HR聊天机器人，指定本地模型路径
            self.hr_chatbot = HRChatbot(
                model_path=self.MODEL_PATH
            )

            # 加载本地模型
            model_loaded = self.hr_chatbot.load_local_model()

            if model_loaded:
                self.status_label.setText("HR模式已就绪（本地模型）")
            else:
                self.status_label.setText("HR模式已就绪（关键词检索）")

        except Exception as e:
            print(f"初始化HR聊天机器人失败: {str(e)}")
            self.status_label.setText("HR模式初始化失败")

    def _init_llm_api(self):
        """初始化LLM API客户端"""
        try:
            self.llm_api = TongyiQianwenAPI()
            self.status_label.setText("就绪")
        except Exception as e:
            self.status_label.setText(f"API初始化失败: {str(e)}")
            self.send_btn.setEnabled(False)

    def _init_speech_manager(self):
        """初始化语音管理器"""
        try:
            self.speech_manager = SpeechManager()
            self.voice_btn.setEnabled(True)

            # 设置默认发音人
            if self.speech_manager:
                self.speech_manager.set_default_person(self.DEFAULT_VOICE_ID)
        except Exception as e:
            self.status_label.setText(f"语音功能初始化失败: {str(e)}")
            self.voice_btn.setEnabled(False)

    def _add_voice_selector(self):
        """添加整合式音色选择组件"""
        self.voice_combo = QComboBox()
        self.voice_combo.setObjectName("voice_combo")
        self.voice_combo.addItems([
            "度逍遥（情感男声）",
            "度丫丫（情感女声）",
            "度小宇（男声）",
            "度米朵（儿童声）",
            "普通女声"
        ])
        self.voice_combo.setCurrentIndex(0)
        self.voice_combo.setMinimumWidth(140)

        # 将组件添加到输入区域布局
        self._add_to_input_layout()

        # 绑定事件
        self.voice_combo.currentIndexChanged.connect(self.on_voice_changed)

    def _add_to_input_layout(self):
        """动态将组件添加到输入区域布局"""
        if hasattr(self, 'input_widget') and self.input_widget.layout():
            input_layout = self.input_widget.layout()
        elif self.tts_btn.parent() and isinstance(self.tts_btn.parent().layout(), QHBoxLayout):
            input_layout = self.tts_btn.parent().layout()
        elif self.centralWidget().layout():
            input_layout = self.centralWidget().layout()
        else:
            return

        index = input_layout.indexOf(self.tts_btn)
        if index != -1:
            input_layout.insertWidget(index + 1, self.voice_combo)
        else:
            input_layout.addWidget(self.voice_combo)

    def on_role_changed(self):
        """角色切换处理 - 仅更新状态变量，不影响对话内容"""
        if self.role_group.isChecked():
            self.current_role = "hr"
            # 保留原对话内容，仅更新处理逻辑标识
            self.status_label.setText("已切换至HR角色模式（内容保持不变）")
        else:
            self.current_role = "normal"
            self.status_label.setText("已切换至普通模式（内容保持不变）")


    def load_dialog_history(self):
        """加载历史记录到界面"""
        self.dialog_display.clear()

        for msg in self.history_manager.history:
            timestamp = msg["time"]
            content = msg["content"]

            if msg["role"] == "user":
                self._add_user_message(timestamp, content)
            else:
                self._add_assistant_message(timestamp, content)

    def _add_user_message(self, timestamp, content):
        """添加用户消息到对话显示区"""
        self.dialog_display.append(f"""
        <div class="timestamp">{timestamp}</div>
        <div class="user-bubble">{content}</div>
        <div style="clear: both;"></div>
        """)

    def _add_assistant_message(self, timestamp, content):
        """添加助手消息到对话显示区"""
        self.dialog_display.append(f"""
        <div class="timestamp">{timestamp}</div>
        <div class="assistant-bubble">{content}</div>
        <div style="clear: both;"></div>
        """)

    def handle_send(self):
        """处理发送按钮点击"""
        question = self.input_edit.toPlainText().strip()
        if not question:
            return

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._add_user_message(timestamp, question)

        self.input_edit.setPlainText("")
        self.status_label.setText("思考中...")
        self._disable_buttons()

        # 根据当前角色选择处理逻辑
        if self.current_role == "hr" and self.hr_chatbot:
            threading.Thread(target=self._hr_answer_thread, args=(question, timestamp), daemon=True).start()
        else:
            threading.Thread(target=self._normal_answer_thread, args=(question, timestamp), daemon=True).start()

    def _hr_answer_thread(self, question, timestamp):
        """HR模式回答线程"""
        try:
            # 使用HR聊天机器人生成回答
            answer = self.hr_chatbot.chat(question)

            # 添加回答到对话显示区
            self._add_assistant_message(timestamp, answer)

            self.signal_emitter.restore_buttons_signal.emit()

            # 语音合成
            if self.tts_enabled and self.speech_manager:
                threading.Thread(target=self._speech_synthesis_thread, args=(answer,), daemon=True).start()

        except Exception as e:
            error_msg = f"处理错误: {str(e)}"
            self.signal_emitter.update_status_signal.emit(error_msg)
        finally:
            self.signal_emitter.restore_buttons_signal.emit()

    def _normal_answer_thread(self, question, timestamp):
        """普通模式回答线程"""
        try:

            history = []
            for i in range(0, len(self.history_manager.history) - 1, 2):
                if i + 1 < len(self.history_manager.history):
                    user_msg = self.history_manager.history[i]["content"]
                    assistant_msg = self.history_manager.history[i + 1]["content"]
                    history.append([user_msg, assistant_msg])

            answer = self.llm_api.get_answer(question, history[-5:])
            self.history_manager.save_history(question, answer)

            # 添加回答到对话显示区
            self._add_assistant_message(timestamp, answer)

            self.signal_emitter.restore_buttons_signal.emit()

            if self.tts_enabled and self.speech_manager:
                threading.Thread(target=self._speech_synthesis_thread, args=(answer,), daemon=True).start()

        except Exception as e:
            error_msg = f"生成回答失败: {str(e)}"
            self.signal_emitter.update_status_signal.emit(error_msg)
        finally:
            self.signal_emitter.restore_buttons_signal.emit()

    def _speech_synthesis_thread(self, text):
        """语音合成线程"""
        try:
            if self.speech_manager:
                tts_result = self.speech_manager.synthesize_speech(text)
                if tts_result is not True:
                    self.signal_emitter.update_status_signal.emit(f"语音播放失败: {tts_result}")
        except Exception as e:
            self.signal_emitter.update_status_signal.emit(f"语音合成错误: {str(e)}")

    def _update_ui_slot(self, html_content):
        """更新UI的槽函数"""
        try:
            self.dialog_display.append(html_content)
            cursor = self.dialog_display.textCursor()
            cursor.movePosition(QTextCursor.End)
            self.dialog_display.setTextCursor(cursor)
            self.dialog_display.ensureCursorVisible()

        except Exception as e:
            print(f"UI更新失败: {str(e)}")
            if self.is_ui_ready:
                self.answer_queue.append(html_content)
                self.process_answer_queue()

    def _disable_buttons(self):
        """禁用按钮"""
        self.send_btn.setEnabled(False)
        self.voice_btn.setEnabled(False)
        self.clear_btn.setEnabled(False)
        self.tts_btn.setEnabled(False)
        if self.voice_combo:
            self.voice_combo.setEnabled(False)

    def _restore_buttons_state(self):
        """恢复按钮状态"""
        self.send_btn.setEnabled(True)
        self.voice_btn.setEnabled(True if self.speech_manager else False)
        self.clear_btn.setEnabled(True)
        self.tts_btn.setEnabled(True)
        if self.voice_combo:
            self.voice_combo.setEnabled(True)
        self.status_label.setText("就绪")
        self.process_answer_queue()

    def process_answer_queue(self):
        """处理缓存的UI更新请求"""
        if not self.is_ui_ready:
            return

        while self.answer_queue:
            try:
                html_content = self.answer_queue.pop(0)
                self.dialog_display.append(html_content)
                cursor = self.dialog_display.textCursor()
                cursor.movePosition(QTextCursor.End)
                self.dialog_display.setTextCursor(cursor)
                self.dialog_display.ensureCursorVisible()

            except Exception as e:
                print(f"处理缓存队列错误: {str(e)}")
                break

    def toggle_voice_recording(self):
        """切换语音录制状态"""
        if self.voice_btn.isEnabled() and not self.recording_cancelled:
            self.start_listening()
        else:
            self.cancel_listening()

    def start_listening(self):
        """开始语音输入"""
        if not self.speech_manager:
            self.status_label.setText("语音功能未初始化")
            return

        self.recording_cancelled = False
        self.status_label.setText("请说话...（点击取消录音）")

        self.current_recording_thread = threading.Thread(
            target=self._speech_recognition_thread,
            daemon=True
        )
        self.current_recording_thread.start()

    def cancel_listening(self):
        """取消语音输入"""
        self.recording_cancelled = True
        self.status_label.setText("录音已取消")

    def _speech_recognition_thread(self):
        """语音识别线程"""
        try:
            text = self.speech_manager.recognize_speech()

            if not self.recording_cancelled:
                self.signal_emitter.update_input_signal.emit(text)
                status_text = "语音输入完成" if text and "失败" not in text else text
            else:
                status_text = "录音已取消"

        except Exception as e:
            status_text = f"语音识别异常: {str(e)}"
        finally:
            if not self.recording_cancelled:
                self.signal_emitter.update_status_signal.emit(status_text)
                self.signal_emitter.restore_voice_button_signal.emit()
            self.recording_cancelled = False

    def _restore_voice_button(self):
        """恢复语音按钮状态 - 不修改输入框内容"""
        self.voice_btn.setEnabled(True)


    def toggle_tts(self):
        """切换语音输出开关"""

        current_input = self.input_edit.toPlainText()

        self.tts_enabled = not self.tts_enabled

        if self.speech_manager:
            self.speech_manager.stop_playback()

        self.status_label.setText(f"语音输出已{'打开' if self.tts_enabled else '关闭'}")


        assert self.input_edit.toPlainText() == current_input, "语音切换不应修改输入内容"

    def on_voice_changed(self, index):
        """切换音色处理"""
        # 音色ID映射关系
        VOICE_ID_MAP = {
            0: 3,  # 度逍遥（情感男声）
            1: 4,  # 度丫丫（情感女声）
            2: 5,  # 度小宇（男声）
            3: 103,  # 度米朵（儿童声）
            4: 0  # 普通女声
        }

        person_id = VOICE_ID_MAP.get(index, self.DEFAULT_VOICE_ID)

        if self.speech_manager:
            success = self.speech_manager.set_default_person(person_id)
            if success:
                current_text = self.voice_combo.currentText()
                self.status_label.setText(f"已切换音色: {current_text}")

    def clear_dialog_history(self):
        """清空对话历史"""
        if self.speech_manager:
            self.speech_manager.stop_playback()

        self.history_manager.clear_history()
        self.dialog_display.clear()
        self.dialog_display.append("<span style='color: gray;'>对话历史已清空</span><br>")



    def keyPressEvent(self, event):
        """键盘事件处理"""
        if self.input_edit.hasFocus():
            if (event.modifiers() & Qt.ControlModifier) and (event.key() in (Qt.Key_Return, Qt.Key_Enter)):
                self.handle_send()
                event.accept()
                return

        super().keyPressEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())