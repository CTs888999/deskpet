"""
桌面宠物 - 一只悬浮在桌面上的可爱小动物
- 始终置顶，可拖拽
- 空闲时浮动 / 随机漫步
- 点击跳起 + 气泡对话
- 右键切换宠物 / 退出
"""
import sys
import random
import math
from PyQt6.QtWidgets import (
    QApplication, QWidget, QMenu,
)
from PyQt6.QtCore import (
    Qt, QTimer, QPoint, QPropertyAnimation,
    QEasingCurve, pyqtProperty, QRectF,
)
from PyQt6.QtGui import (
    QPainter, QFont, QColor, QPen, QBrush,
    QFontMetrics, QMouseEvent,
)


# ========== 宠物角色库 ==========
PETS = {
    "🐱 小猫咪": {
        "emoji": "🐱",
        "bubbles": ["喵~", "摸我干嘛！", "好舒服~", "喵喵喵？", "饿了呢…", "陪我玩！"],
    },
    "🐶 小狗狗": {
        "emoji": "🐶",
        "bubbles": ["汪！", "带我出去玩！", "好开心~", "汪汪汪！", "你回来啦！"],
    },
    "🐰 小兔子": {
        "emoji": "🐰",
        "bubbles": ["蹦蹦跳~", "胡萝卜呢？", "别捏我耳朵！", "呼噜呼噜…"],
    },
    "🐼 熊猫": {
        "emoji": "🐼",
        "bubbles": ["竹子真好吃", "zzZ…", "要抱抱~", "滚来滚去！"],
    },
    "🐧 企鹅": {
        "emoji": "🐧",
        "bubbles": ["好冷啊~", "滑冰去！", "扑通！", "摇摇摆摆…"],
    },
    "🦊 小狐狸": {
        "emoji": "🦊",
        "bubbles": ["狡猾！", "嘿嘿嘿~", "你来抓我呀！", "森林之王！"],
    },
}


# ========== 宠物窗口 ==========
class DeskPet(QWidget):
    """桌面宠物主窗口"""

    def __init__(self, parent=None):
        super().__init__(parent)

        # --- 窗口属性 ---
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint        # 无边框
            | Qt.WindowType.WindowStaysOnTopHint     # 始终置顶
            | Qt.WindowType.Tool                     # 不在任务栏显示
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)  # 透明背景
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)  # 点击不抢焦点

        # --- 宠物状态 ---
        self.pet_size = 128          # 窗口大小
        self.pet_name = "🐱 小猫咪"
        self.pet_data = PETS[self.pet_name]
        self.facing_right = True     # 面向方向

        # --- 动画状态 ---
        self._scale = 1.0            # 缩放（弹跳用）
        self._offset_y = 0.0         # 垂直偏移（浮动用）
        self._walk_x = 0             # 水平漫步偏移
        self._bubble_text = ""       # 气泡文字
        self._bubble_timer = 0       # 气泡剩余帧数
        self._shake = 0.0            # 抖动

        # --- 拖拽 ---
        self.dragging = False
        self.drag_start = QPoint()
        self.window_start = QPoint()
        self._was_moved = False      # 区分单击和拖拽

        # --- 漫步 ---
        self.walk_speed = 0
        self.walk_target = 0
        self.walk_steps = 0
        self.idle_timer_count = 0

        # --- 窗口初始位置 ---
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(self.pet_size, self.pet_size)
        self.move(
            screen.right() - self.pet_size - 50,
            screen.bottom() - self.pet_size - 100,
        )

        # --- 定时器 ---
        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._animate)
        self.anim_timer.start(33)  # ~30 FPS

        # --- 弹跳动画 ---
        self.bounce_anim = QPropertyAnimation(self, b"scale")
        self.bounce_anim.setDuration(400)
        self.bounce_anim.setEasingCurve(QEasingCurve.Type.OutElastic)

        # --- 随机漫步触发 ---
        self.wander_timer = QTimer(self)
        self.wander_timer.timeout.connect(self._maybe_wander)
        self.wander_timer.start(2000)  # 每2秒考虑一次

    # ========== 动画状态属性 ==========

    def get_scale(self):
        return self._scale

    def set_scale(self, value):
        self._scale = value
        self.update()

    scale = pyqtProperty(float, get_scale, set_scale)

    # ========== 绘制 ==========

    def paintEvent(self, event):
        """绘制宠物 emoji + 气泡 + 效果"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        center_x = self.width() / 2 + self._walk_x
        center_y = self.height() / 2 + self._offset_y

        # --- 抖动效果 ---
        shake_x = self._shake * random.uniform(-2, 2) if self._shake else 0

        # --- 绘制阴影 ---
        shadow_offset = 4 + abs(self._offset_y) * 0.3
        painter.save()
        painter.translate(center_x + shake_x, center_y + shadow_offset)
        painter.scale(self._scale * 0.9, self._scale * 0.9)
        painter.setOpacity(0.15)
        self._draw_emoji(painter)
        painter.restore()

        # --- 绘制宠物 ---
        painter.save()
        painter.translate(center_x + shake_x, center_y)
        # 面向翻转
        if not self.facing_right:
            painter.scale(-1, 1)
        painter.scale(self._scale, self._scale)
        self._draw_emoji(painter)
        painter.restore()

        # --- 绘制气泡 ---
        if self._bubble_text and self._bubble_timer > 0:
            self._draw_bubble(painter, center_x, center_y)

    def _draw_emoji(self, painter: QPainter):
        """绘制宠物 emoji 文字"""
        font = QFont("Segoe UI Emoji", 64)
        font.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
        painter.setFont(font)
        painter.drawText(
            QRectF(-self.pet_size / 2, -self.pet_size / 2,
                    self.pet_size, self.pet_size),
            Qt.AlignmentFlag.AlignCenter,
            self.pet_data["emoji"],
        )

    def _draw_bubble(self, painter: QPainter, cx: float, cy: float):
        """绘制对话气泡"""
        text = self._bubble_text
        font = QFont("Microsoft YaHei", 11)
        painter.setFont(font)
        fm = QFontMetrics(font)
        text_width = fm.horizontalAdvance(text) + 20
        text_height = fm.height() + 12

        # 气泡位置（宠物头上方）
        bubble_x = cx - text_width / 2
        bubble_y = cy - self.pet_size / 2 - text_height - 10

        # 透明度渐变
        alpha = min(1.0, self._bubble_timer / 20.0)
        if self._bubble_timer < 30:
            alpha = self._bubble_timer / 30.0
        painter.setOpacity(alpha * 0.9)

        # 气泡背景
        bubble_rect = QRectF(bubble_x, bubble_y, text_width, text_height)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(255, 255, 255, 220)))
        painter.drawRoundedRect(bubble_rect, 12, 12)

        # 小三角
        tri_x = cx
        tri_y = bubble_y + text_height
        tri = [
            QPoint(int(tri_x - 6), int(tri_y)),
            QPoint(int(tri_x + 6), int(tri_y)),
            QPoint(int(tri_x), int(tri_y + 8)),
        ]
        from PyQt6.QtGui import QPolygon
        painter.drawPolygon(QPolygon(tri))

        # 气泡文字
        painter.setPen(QColor(50, 50, 50))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setOpacity(alpha)
        painter.drawText(
            QRectF(bubble_x, bubble_y, text_width, text_height),
            Qt.AlignmentFlag.AlignCenter,
            text,
        )

    # ========== 鼠标事件 ==========

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = True
            self.drag_start = event.globalPosition().toPoint()
            self.window_start = self.pos()
            self._was_moved = False
            self._bubble_text = ""
            self._bubble_timer = 0
        elif event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event: QMouseEvent):
        if self.dragging:
            delta = event.globalPosition().toPoint() - self.drag_start
            if abs(delta.x()) > 3 or abs(delta.y()) > 3:
                self._was_moved = True
            new_pos = self.window_start + delta
            self.move(new_pos)
            # 根据拖拽方向决定面向
            if delta.x() > 0:
                self.facing_right = True
            elif delta.x() < 0:
                self.facing_right = False

    def mouseReleaseEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = False
            if not self._was_moved:
                # 单击 → 弹跳 + 气泡
                self._on_clicked()

    def enterEvent(self, event):
        """鼠标进入 → 宠物看向鼠标"""
        cursor = self.cursor().pos()
        pet_center = self.geometry().center()
        self.facing_right = cursor.x() > pet_center.x()
        self.update()

    # ========== 交互 ==========

    def _on_clicked(self):
        """被点击时的反应"""
        # 弹跳
        self.bounce_anim.stop()
        self.bounce_anim.setStartValue(1.0)
        self.bounce_anim.setKeyValueAt(0.3, 1.35)
        self.bounce_anim.setKeyValueAt(0.6, 0.85)
        self.bounce_anim.setEndValue(1.0)
        self.bounce_anim.start()

        # 随机气泡
        self._bubble_text = random.choice(self.pet_data["bubbles"])
        self._bubble_timer = 80  # ~2.5 秒

        # 轻微抖动
        self._shake = 3.0

    def _show_context_menu(self, pos):
        """右键菜单"""
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background: #fff;
                border: 1px solid #ddd;
                border-radius: 8px;
                padding: 4px;
            }
            QMenu::item {
                padding: 8px 40px 8px 16px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background: #f0f0f0;
            }
        """)

        # 切换宠物子菜单
        pet_menu = menu.addMenu("🔄 切换宠物")
        for name in PETS:
            action = pet_menu.addAction(name)
            action.triggered.connect(lambda checked, n=name: self._switch_pet(n))

        menu.addSeparator()
        hide_action = menu.addAction("🙈 隐藏（到托盘）")
        hide_action.triggered.connect(self._on_quit)
        quit_action = menu.addAction("👋 退出")
        quit_action.triggered.connect(self._on_quit)

        menu.exec(pos)

    def _switch_pet(self, name):
        """切换宠物角色"""
        self.pet_name = name
        self.pet_data = PETS[name]
        self._bubble_text = f"我是{name[2:]}！"
        self._bubble_timer = 60
        self.bounce_anim.stop()
        self.bounce_anim.setStartValue(1.0)
        self.bounce_anim.setKeyValueAt(0.3, 1.3)
        self.bounce_anim.setEndValue(1.0)
        self.bounce_anim.start()
        self.update()

    def _on_quit(self):
        QApplication.quit()

    # ========== 动画循环 ==========

    def _animate(self):
        """每帧更新：空闲浮动 / 漫步 / 抖动衰减 / 气泡倒计时"""
        frame = self.idle_timer_count / 20.0

        # 空闲浮动（正弦波）
        self._offset_y = math.sin(frame * 1.5) * 6

        # 漫步
        if self.walk_steps > 0 and not self.dragging:
            self._walk_x += self.walk_speed
            self.walk_steps -= 1
            # 边界弹回
            screen = QApplication.primaryScreen().availableGeometry()
            pet_x = self.x() + int(self._walk_x)
            if pet_x < screen.left() + 20:
                self._walk_x = screen.left() + 20 - self.x()
                self.walk_speed *= -1
                self.facing_right = True
            elif pet_x > screen.right() - self.pet_size - 20:
                self._walk_x = screen.right() - self.pet_size - 20 - self.x()
                self.walk_speed *= -1
                self.facing_right = False
        elif self.walk_steps <= 0 and abs(self._walk_x) > 0.5:
            # 慢慢归位
            self._walk_x *= 0.9
            if abs(self._walk_x) < 0.5:
                self._walk_x = 0

        # 抖动衰减
        if self._shake > 0:
            self._shake *= 0.85
            if self._shake < 0.1:
                self._shake = 0

        # 气泡倒计时
        if self._bubble_timer > 0:
            self._bubble_timer -= 1
            if self._bubble_timer == 0:
                self._bubble_text = ""

        self.idle_timer_count += 1
        self.update()

    def _maybe_wander(self):
        """随机决定是否开始漫步"""
        if self.dragging or self.walk_steps > 0:
            return
        # 20% 概率开始漫步
        if random.random() < 0.2:
            self.walk_steps = random.randint(20, 80)
            self.walk_speed = random.choice([-2, -1.5, 1.5, 2])
            self.facing_right = self.walk_speed > 0


# ========== 启动 ==========
def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    pet = DeskPet()
    pet.show()

    print("Desktop pet started! Right-click to switch pet or quit.")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
