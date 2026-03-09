"""
DJI-Style Drone Prototype — PID Controller
============================================
Computes simulated drone movement commands based on
tracking error (target position vs. frame center).
"""

import time
import config


class PIDController:
    """Single-axis PID controller with deadzone and output clamping."""

    def __init__(self, kp=None, ki=None, kd=None):
        self.kp = kp if kp is not None else config.PID_KP
        self.ki = ki if ki is not None else config.PID_KI
        self.kd = kd if kd is not None else config.PID_KD

        self._prev_error = 0
        self._integral = 0
        self._prev_time = time.time()

    def reset(self):
        """Reset accumulated state."""
        self._prev_error = 0
        self._integral = 0
        self._prev_time = time.time()

    def compute(self, target, current):
        """
        Compute PID output for a single axis.

        Args:
            target: desired position (pixels)
            current: actual position (pixels)

        Returns:
            Control output (float), clamped to ±PID_OUTPUT_LIMIT
        """
        error = target - current

        # Deadzone — no correction for small errors
        if abs(error) < config.PID_DEADZONE:
            self._prev_error = error
            return 0.0

        now = time.time()
        dt = now - self._prev_time
        if dt <= 0:
            dt = 0.001
        self._prev_time = now

        # PID terms
        p_term = self.kp * error
        self._integral += error * dt
        i_term = self.ki * self._integral
        d_term = self.kd * (error - self._prev_error) / dt

        self._prev_error = error

        output = p_term + i_term + d_term

        # Clamp output
        limit = config.PID_OUTPUT_LIMIT
        return max(-limit, min(limit, output))


class DroneControlEngine:
    """
    Simulated drone movement controller.
    Computes yaw, pitch, and throttle from tracking error.
    In prototype mode, outputs are printed to console.
    """

    def __init__(self):
        self.yaw_pid = PIDController()       # Horizontal (left/right)
        self.pitch_pid = PIDController()     # Forward/backward
        self.throttle_pid = PIDController()  # Altitude (optional)

        # Frame center (set when frame size is known)
        self.frame_center_x = config.PREVIEW_RES[0] // 2
        self.frame_center_y = config.PREVIEW_RES[1] // 2

        # Latest control outputs
        self.yaw_output = 0.0
        self.pitch_output = 0.0
        self.throttle_output = 0.0

    def reset(self):
        """Reset all PID controllers."""
        self.yaw_pid.reset()
        self.pitch_pid.reset()
        self.throttle_pid.reset()
        self.yaw_output = 0.0
        self.pitch_output = 0.0
        self.throttle_output = 0.0

    def update(self, target_x, target_y):
        """
        Compute drone control outputs from target position.

        Args:
            target_x: Target X position in preview frame coordinates
            target_y: Target Y position in preview frame coordinates

        Returns:
            (yaw, pitch, throttle) control outputs
        """
        # Error = Target - Center
        self.yaw_output = self.yaw_pid.compute(
            self.frame_center_x, target_x
        )
        self.pitch_output = self.pitch_pid.compute(
            self.frame_center_y, target_y
        )
        # Throttle: keep target vertically centered
        self.throttle_output = self.throttle_pid.compute(
            self.frame_center_y, target_y
        ) * 0.5  # Reduced gain for altitude

        return self.yaw_output, self.pitch_output, self.throttle_output

    def get_status_text(self):
        """Get formatted control output string for display."""
        return (f"YAW: {self.yaw_output:+6.1f}  "
                f"PITCH: {self.pitch_output:+6.1f}  "
                f"THROT: {self.throttle_output:+6.1f}")
