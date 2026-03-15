# @Version : 2.4 (Scale Optimized)
# @Author  : Zebraaa
# @File    : FK_Visualization_Scale.py
# !/usr/bin/env python3
"""
自定义控制器正运动学解算可视化程序 (尺度优化版)
优化内容：
1. 引入 VISUAL_SCALE (显示放大系数)，将 0.3m 的小范围移动放大显示，便于观察。
2. 添加世界坐标系刻度参考（模拟 10cm 间隔的网格）。
3. 演示模式调整为 ±15cm 范围，模拟真实工作空间。
"""

import sys
import struct
import threading
import time
from queue import Queue, Empty
import numpy as np

# PyQt5和pyqtgraph导入
from PyQt5.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QWidget, QLabel, QComboBox, QPushButton
from PyQt5.QtCore import QTimer, Qt
import pyqtgraph as pg
import pyqtgraph.opengl as gl

# 串口库导入检查
try:
    import serial
    import serial.tools.list_ports

    SERIAL_AVAILABLE = True
except ImportError:
    SERIAL_AVAILABLE = False
    print("错误: 未检测到 pyserial 库。请在终端运行: pip install pyserial")

# ==========================================
# 关键配置：显示比例因子
# ------------------------------------------
# 你的实际移动范围约 0.3m (30cm)。
# 默认 3D 场景中 1.0 单位看起来比较适中。
# 设置为 10.0 意味着：下位机移动 0.1m (10cm) -> 屏幕上移动 1.0 单位。
# 如果觉得太灵敏，可以改为 5.0；觉得不够明显，可以改为 20.0。
# ==========================================
VISUAL_SCALE = 20.0


class JustFloatParser:
    """JustFloat协议解析器"""
    FRAME_END = b'\x00\x00\x80\x7F'

    def __init__(self):
        self.buffer = bytearray()
        self.frame_size = 68
        self.matrix_size = 64

    def parse_frame(self, data):
        if len(data) != self.frame_size:
            return None
        if data[-4:] != self.FRAME_END:
            return None
        matrix_data = data[:self.matrix_size]
        try:
            floats = struct.unpack('<16f', matrix_data)
            matrix = np.array(floats).reshape(4, 4)
            if not np.all(np.isfinite(matrix)):
                return None
            return matrix
        except struct.error:
            return None

    def process_data(self, new_data):
        self.buffer.extend(new_data)
        frames = []
        while len(self.buffer) >= self.frame_size:
            found_frame = False
            for i in range(len(self.buffer) - self.frame_size + 1):
                if self.buffer[i + self.matrix_size:i + self.frame_size] == self.FRAME_END:
                    frame_data = bytes(self.buffer[i:i + self.frame_size])
                    matrix = self.parse_frame(frame_data)
                    if matrix is not None:
                        frames.append(matrix)
                    del self.buffer[:i + self.frame_size]
                    found_frame = True
                    break
            if not found_frame:
                keep_len = min(len(self.buffer), self.frame_size - 1)
                self.buffer = self.buffer[-keep_len:] if keep_len > 0 else bytearray()
                break
        return frames


class SerialReader(threading.Thread):
    """串口读取线程"""

    def __init__(self, port_name, baudrate=9600, data_queue=None):
        super().__init__()
        self.port_name = port_name
        self.baudrate = baudrate
        self.data_queue = data_queue if data_queue else Queue(maxsize=100)
        self.parser = JustFloatParser()
        self.running = True
        self.serial = None

    def run(self):
        if not SERIAL_AVAILABLE:
            return
        try:
            self.serial = serial.Serial(
                port=self.port_name, baudrate=self.baudrate,
                bytesize=serial.EIGHTBITS, parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE, timeout=0.1
            )
            print(f"串口 {self.port_name} 已连接")
            while self.running:
                try:
                    if self.serial.in_waiting > 0:
                        data = self.serial.read(self.serial.in_waiting)
                        frames = self.parser.process_data(data)
                        for matrix in frames:
                            try:
                                self.data_queue.put_nowait(matrix)
                            except:
                                try:
                                    self.data_queue.get_nowait()
                                    self.data_queue.put_nowait(matrix)
                                except:
                                    pass
                except serial.SerialException:
                    break
        except serial.SerialException as e:
            print(f"串口连接失败: {e}")
        finally:
            if self.serial and self.serial.is_open:
                self.serial.close()

    def stop(self):
        self.running = False


class Visualization3D(QMainWindow):
    """3D可视化主窗口"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_matrix = np.eye(4)
        self.data_queue = Queue(maxsize=100)
        self.serial_reader = None
        self.has_real_data = False

        self.init_ui()
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.update_visualization)
        self.update_timer.start(20)
        self.auto_connect_serial()

    def init_ui(self):
        self.setWindowTitle(f"正运动学可视化 (显示比例: {VISUAL_SCALE}x)")
        self.setGeometry(100, 100, 1200, 800)
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)

        # --- 控制面板 ---
        control_widget = QWidget()
        control_layout = QVBoxLayout(control_widget)
        port_layout = QVBoxLayout()
        port_layout.addWidget(QLabel("串口设置:"))
        self.port_combo = QComboBox()
        self.refresh_ports()
        port_layout.addWidget(self.port_combo)
        refresh_btn = QPushButton("刷新串口列表")
        refresh_btn.clicked.connect(self.refresh_ports)
        port_layout.addWidget(refresh_btn)
        self.connect_btn = QPushButton("连接串口")
        self.connect_btn.clicked.connect(self.toggle_serial_connection)
        port_layout.addWidget(self.connect_btn)
        control_layout.addLayout(port_layout)

        self.status_label = QLabel("状态: 等待连接...")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("font-weight: bold; color: #333;")
        control_layout.addWidget(self.status_label)

        # 添加说明标签
        info_label = QLabel(f"当前显示比例: {VISUAL_SCALE}x\n(实际移动0.1m -> 屏幕移动{0.1 * VISUAL_SCALE:.1f}单位)")
        info_label.setAlignment(Qt.AlignCenter)
        info_label.setStyleSheet("color: #666; font-size: 10px;")
        control_layout.addWidget(info_label)

        layout.addWidget(control_widget)

        # --- 3D可视化区域 ---
        self.gl_widget = gl.GLViewWidget()
        # 调整相机距离，稍微拉远一点以适应放大后的显示
        self.gl_widget.setCameraPosition(distance=12, elevation=30, azimuth=45)
        self.gl_widget.setBackgroundColor('k')  # 更换为黑色

        self.add_world_axes()
        self.cube = self.create_cube()
        self.gl_widget.addItem(self.cube)
        self.local_axes = self.create_local_axes()
        self.gl_widget.addItem(self.local_axes)

        layout.addWidget(self.gl_widget, 1)

    def add_world_axes(self):
        """添加世界坐标系及参考网格"""
        # 1. 主坐标轴 (带箭头感的粗线)
        axis_len = 5.0  # 坐标轴长度 (对应 0.5m 范围)
        axis_data = [
            ([[0, 0, 0], [axis_len, 0, 0]], (1, 0, 0, 1)),  # X 红
            ([[0, 0, 0], [0, axis_len, 0]], (0, 1, 0, 1)),  # Y 绿
            ([[0, 0, 0], [0, 0, axis_len]], (0, 0, 1, 1)),  # Z 蓝
        ]
        for pts, color in axis_data:
            axis = gl.GLLinePlotItem(pos=np.array(pts), color=color, width=2.5, antialias=True)
            self.gl_widget.addItem(axis)

        # 2. 添加参考网格 (对应实际 10cm, 20cm, 30cm 的位置)
        # 由于我们放大了10倍，所以 10cm (0.1m) 在屏幕上对应 1.0 单位
        grid_color = (0.7, 0.7, 0.7, 0.5)  # 浅灰色半透明
        grid_width = 1.0

        # 在 X=1, 2, 3 (对应10, 20, 30cm) 处画线
        for i in range(1, 5):
            # XZ平面上的参考线 (Y=0)
            self.gl_widget.addItem(
                gl.GLLinePlotItem(pos=np.array([[i, 0, 0], [i, 0, 3]]), color=grid_color, width=grid_width))
            self.gl_widget.addItem(
                gl.GLLinePlotItem(pos=np.array([[0, 0, i], [3, 0, i]]), color=grid_color, width=grid_width))

            # YZ平面上的参考线 (X=0)
            self.gl_widget.addItem(
                gl.GLLinePlotItem(pos=np.array([[0, i, 0], [0, i, 3]]), color=grid_color, width=grid_width))
            self.gl_widget.addItem(
                gl.GLLinePlotItem(pos=np.array([[0, 0, i], [0, 3, i]]), color=grid_color, width=grid_width))

    def create_cube(self):
        """创建立方体"""
        self.cube_verts_base = np.array([
            [-0.5, -0.5, -0.5], [0.5, -0.5, -0.5], [0.5, 0.5, -0.5], [-0.5, 0.5, -0.5],
            [-0.5, -0.5, 0.5], [0.5, -0.5, 0.5], [0.5, 0.5, 0.5], [-0.5, 0.5, 0.5]
        ])
        edges_idx = np.array([
            [0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4], [0, 4], [1, 5], [2, 6], [3, 7]
        ])
        self.cube_template = self.cube_verts_base[edges_idx.flatten()]

        cube = gl.GLLinePlotItem(
            pos=self.cube_template, color=(0.1, 0.5, 0.9, 1), width=3.0, antialias=True, mode='lines'
        )
        return cube

    def create_local_axes(self):
        """创建局部坐标系"""
        axis_len = 1.5  # 稍微长一点，明显一点
        axes_verts = np.array([
            [0, 0, 0], [axis_len, 0, 0], [0, 0, 0], [0, axis_len, 0], [0, 0, 0], [0, 0, axis_len]
        ])
        colors = np.array([
            [1, 0, 0, 1], [1, 0, 0, 1], [0, 1, 0, 1], [0, 1, 0, 1], [0, 0, 1, 1], [0, 0, 1, 1]
        ])
        axes = gl.GLLinePlotItem(pos=axes_verts, color=colors, width=4, mode='lines')  # 加粗
        return axes

    def refresh_ports(self):
        self.port_combo.clear()
        if not SERIAL_AVAILABLE:
            self.port_combo.addItem("pyserial未安装")
            return
        ports = serial.tools.list_ports.comports()
        if not ports:
            self.port_combo.addItem("未检测到串口")
        else:
            # 遍历所有端口并添加到下拉框
            for port in ports:
                self.port_combo.addItem(f"{port.device} - {port.description}")
            
            # --- 修改开始 ---
            # 自动选中 STM32 设备 (VID: 0x0483, PID: 0x5740)
            # 这里的 0x0483 和 0x5740 就是您 lsusb 看到的 ID
            found_target = False
            for i in range(self.port_combo.count()):
                # 获取下拉框文本，格式如 "/dev/ttyACM0 - STMicroelectronics..."
                item_text = self.port_combo.itemText(i)
                # 判断是否包含设备路径或特征描述
                # 方法1：判断是否包含 ttyACM (Linux下STM32常见名称)
                if "ttyACM" in item_text:
                    self.port_combo.setCurrentIndex(i)
                    found_target = True
                    break

    def auto_connect_serial(self):
        if not SERIAL_AVAILABLE: return
        
        # 获取当前所有串口列表
        ports = serial.tools.list_ports.comports()
        
        for port in ports:
            # 方法A: 根据设备VID/PID精确匹配 (推荐)
            # 您的设备 VID:PID 为 0483:5740
            if port.vid == 0x0483 and port.pid == 0x5740:
                print(f"自动检测到 STM32 设备: {port.device}")
                self.connect_serial(port.device)
                return

    def connect_serial(self, port_name):
        if self.serial_reader and self.serial_reader.is_alive():
            self.serial_reader.stop()
            self.serial_reader.join(timeout=1)
        self.serial_reader = SerialReader(port_name=port_name, baudrate=9600, data_queue=self.data_queue)
        self.serial_reader.start()
        self.status_label.setText(f"状态: 已连接 {port_name} (等待数据...)")
        self.connect_btn.setText("断开连接")

    def toggle_serial_connection(self):
        if self.serial_reader and self.serial_reader.is_alive():
            self.serial_reader.stop()
            self.serial_reader.join(timeout=1)
            self.serial_reader = None
            self.status_label.setText("状态: 已断开连接")
            self.connect_btn.setText("连接串口")
        else:
            port_text = self.port_combo.currentText()
            if " - " in port_text:
                port_name = port_text.split(" - ")[0]
            else:
                port_name = port_text
            if "未检测到" in port_name or "pyserial" in port_name:
                self.status_label.setText("错误: 无可用串口")
                return
            self.connect_serial(port_name)

    def update_visualization(self):
        """主更新循环"""
        latest_matrix = None
        while True:
            try:
                latest_matrix = self.data_queue.get_nowait()
            except Empty:
                break

        if latest_matrix is not None:
            self.has_real_data = True
            self.current_matrix = latest_matrix
            self.apply_transformation(self.current_matrix)
            pos = self.current_matrix[:3, 3]
            # 显示真实物理单位
            self.status_label.setText(f"实时位置: X={pos[0]:.3f}m, Y={pos[1]:.3f}m, Z={pos[2]:.3f}m")
        else:
            self.has_real_data = False
            self.demo_mode()

    def apply_transformation(self, matrix):
        """应用变换矩阵 (核心修改：应用比例因子)"""
        # 1. 提取位置并放大显示
        pos_real = matrix[:3, 3]
        pos_visual = pos_real * VISUAL_SCALE
        
        # 2. 提取旋转
        rotation = matrix[:3, :3]

        # 3. 更新立方体
        # 注意：位移使用的是 pos_visual
        trans_verts = self.cube_template @ rotation.T + pos_visual
        self.cube.setData(pos=trans_verts)

        # 4. 更新局部坐标系
        axis_len = 1.5
        # 构造局部坐标轴顶点
        axes_verts = np.array([
            [0, 0, 0], [axis_len, 0, 0],
            [0, 0, 0], [0, axis_len, 0],
            [0, 0, 0], [0, 0, axis_len]
        ])
        # 应用旋转和平移 (位移使用 pos_visual)
        trans_axes = axes_verts @ rotation.T + pos_visual
        self.local_axes.setData(pos=trans_axes)

    def demo_mode(self):
        """演示模式：模拟 30cm x 30cm x 20cm 的工作范围"""
        t = time.time()

        # 模拟小范围移动 (-0.15m 到 +0.15m)
        # 这里的数值是真实物理单位
        trans_x = 0.15 * np.sin(t * 0.8)
        trans_y = 0.15 * np.cos(t * 0.6)
        trans_z = 0.10 * np.sin(t * 1.0)  # Z轴范围小一点 (20cm)

        # 旋转稍微慢一点
        angle = t * 0.4
        rz = np.array([
            [np.cos(angle), -np.sin(angle), 0, 0],
            [np.sin(angle), np.cos(angle), 0, 0],
            [0, 0, 1, 0],
            [0, 0, 0, 1]
        ])

        # 构造变换矩阵
        demo_mat = np.eye(4)
        demo_mat[:3, :3] = rz[:3, :3]
        demo_mat[0, 3] = trans_x
        demo_mat[1, 3] = trans_y
        demo_mat[2, 3] = trans_z

        self.apply_transformation(demo_mat)

        if self.serial_reader and self.serial_reader.is_alive():
            self.status_label.setText("状态: 已连接，无数据输入 (演示中)")
        else:
            self.status_label.setText("状态: 未连接串口 (演示中)")

    def closeEvent(self, event):
        if self.serial_reader and self.serial_reader.is_alive():
            self.serial_reader.stop()
            self.serial_reader.join(timeout=1)
        self.update_timer.stop()
        event.accept()


def main():
    app = QApplication(sys.argv)
    pg.setConfigOptions(antialias=True)
    window = Visualization3D()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()