import rclpy
from rclpy.node import Node
from unitree_go.msg import LowCmd, LowState
import math

class SafeNode(Node):
    def __init__(self):
        super().__init__('safe_node')
        self.sub_in = self.create_subscription(LowCmd, '/lowcmd_bare', self.cb_in, 10)
        self.sub_st = self.create_subscription(LowState, '/lowstate', self.cb_st, 10)
        self.pub_out = self.create_publisher(LowCmd, '/lowcmd', 10)
        self.tmr = self.create_timer(0.02, self.cb_tmr)
        self.q_safe = [0.0] * 12
        self.t_last = self.get_clock().now()
        self.last_msg = LowCmd()
        self.has_cmd = False  # Флаг: была ли хоть одна валидная команда
        self.q_min = [-0.863, -0.686, -2.818, -0.863, -0.686, -2.818,
                      -0.863, -0.686, -2.818, -0.863, -0.686, -2.818]
        self.q_max = [0.863, 4.501, -0.888, 0.863, 4.501, -0.888,
                      0.863, 4.501, -0.888, 0.863, 4.501, -0.888]
        self.dq_max = math.radians(5.0)

    def cb_st(self, msg):
        pass

    def cb_in(self, msg):
        for i in range(12):
            m = msg.motor_cmd[i]
            if (math.isnan(m.q) or math.isinf(m.q) or
                math.isnan(m.dq) or math.isinf(m.dq) or
                math.isnan(m.tau) or math.isinf(m.tau) or
                math.isnan(m.kp) or math.isinf(m.kp) or
                math.isnan(m.kd) or math.isinf(m.kd)):
                return  # Отклоняем всю команду
        if abs(msg.motor_cmd[0].q) > 0.3 and msg.motor_cmd[1].q < 0.5:
            return  # FR опасен
        if abs(msg.motor_cmd[3].q) > 0.3 and msg.motor_cmd[4].q < 0.5:
            return  # FL опасен
        self.t_last = self.get_clock().now()
        out = LowCmd()
        for i in range(12):
            q_tar = msg.motor_cmd[i].q
            if q_tar < self.q_min[i]:
                q_tar = self.q_min[i]
            elif q_tar > self.q_max[i]:
                q_tar = self.q_max[i]
            dq = q_tar - self.q_safe[i]
            if abs(dq) > self.dq_max:
                q_tar = self.q_safe[i] + math.copysign(self.dq_max, dq)
            self.q_safe[i] = q_tar
            out.motor_cmd[i].mode = 0x0A
            out.motor_cmd[i].q = q_tar
            out.motor_cmd[i].dq = 0.0
            out.motor_cmd[i].tau = 0.0
            out.motor_cmd[i].kp = 40.0
            out.motor_cmd[i].kd = 1.0

        self.last_msg = out
        self.has_cmd = True  # Запоминаем, что команда была
        self.pub_out.publish(out)

    def cb_tmr(self):
        if not self.has_cmd:
            return
        now = self.get_clock().now()
        dt = (now - self.t_last).nanoseconds / 1e9
        if dt > 0.5:
            hold = LowCmd()
            for i in range(12):
                hold.motor_cmd[i].mode = 0x0A
                hold.motor_cmd[i].q = self.q_safe[i]
                hold.motor_cmd[i].dq = 0.0
                hold.motor_cmd[i].tau = 0.0
                hold.motor_cmd[i].kp = 40.0
                hold.motor_cmd[i].kd = 1.0
            self.pub_out.publish(hold)
        else:
            self.pub_out.publish(self.last_msg)

rclpy.init()
node = SafeNode()
rclpy.spin(node)
node.destroy_node()
rclpy.shutdown()
