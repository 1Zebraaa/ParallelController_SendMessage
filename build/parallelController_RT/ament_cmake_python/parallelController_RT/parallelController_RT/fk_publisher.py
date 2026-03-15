#!/usr/bin/env python3
import struct
import threading
import rclpy
from rclpy.node import Node
from std_msgs.msg import Float32MultiArray
from queue import Queue, Empty
import numpy as np
import serial
import serial.tools.list_ports

class JustFloatParser:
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
        try:
            floats = struct.unpack('<16f', data[:self.matrix_size])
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
            found = False
            for i in range(len(self.buffer) - self.frame_size + 1):
                if self.buffer[i+self.matrix_size:i+self.frame_size] == self.FRAME_END:
                    matrix = self.parse_frame(bytes(self.buffer[i:i+self.frame_size]))
                    if matrix is not None:
                        frames.append(matrix)
                    del self.buffer[:i+self.frame_size]
                    found = True
                    break
            if not found:
                keep = min(len(self.buffer), self.frame_size - 1)
                self.buffer = self.buffer[-keep:] if keep > 0 else bytearray()
                break
        return frames


class SerialReader(threading.Thread):
    def __init__(self, port_name, baudrate=9600, data_queue=None):
        super().__init__(daemon=True)
        self.port_name = port_name
        self.baudrate = baudrate
        self.data_queue = data_queue if data_queue else Queue(maxsize=100)
        self.parser = JustFloatParser()
        self.running = True

    def run(self):
        try:
            ser = serial.Serial(
                port=self.port_name, baudrate=self.baudrate,
                bytesize=serial.EIGHTBITS, parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE, timeout=0.1
            )
            print(f'[串口] 已连接: {self.port_name}')
            while self.running:
                if ser.in_waiting > 0:
                    data = ser.read(ser.in_waiting)
                    for matrix in self.parser.process_data(data):
                        try:
                            self.data_queue.put_nowait(matrix)
                        except:
                            pass
        except serial.SerialException as e:
            print(f'[串口] 连接失败: {e}')

    def stop(self):
        self.running = False


class FKPublisher(Node):
    def __init__(self):
        super().__init__('fk_publisher')
        self.publisher_ = self.create_publisher(Float32MultiArray, 'fk_matrix', 10)
        self.data_queue = Queue(maxsize=100)

        # 自动查找串口
        port = self.find_serial_port()
        if port:
            self.serial_reader = SerialReader(port, baudrate=9600, data_queue=self.data_queue)
            self.serial_reader.start()
        else:
            self.get_logger().warn('未找到串口设备，请检查连接！')

        self.timer = self.create_timer(0.02, self.publish_matrix)  # 50Hz

    def find_serial_port(self):
        ports = serial.tools.list_ports.comports()
        for p in ports:
            if p.vid == 0x0483 and p.pid == 0x5740:
                self.get_logger().info(f'找到 STM32 设备: {p.device}')
                return p.device
        self.get_logger().warn('未找到 STM32，尝试第一个可用串口...')
        if ports:
            return ports[0].device
        return None

    def publish_matrix(self):
        try:
            matrix = self.data_queue.get_nowait()
            msg = Float32MultiArray()
            msg.data = matrix.flatten().tolist()
            self.publisher_.publish(msg)
            self.get_logger().info(f'发布矩阵: pos=({matrix[0,3]:.3f}, {matrix[1,3]:.3f}, {matrix[2,3]:.3f})')
        except Empty:
            pass


def main(args=None):
    rclpy.init(args=args)
    node = FKPublisher()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()
