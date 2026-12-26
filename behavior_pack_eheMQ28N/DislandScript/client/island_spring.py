# -*- coding: utf-8 -*-
"""Analytic spring sampling; playback is performed by JSON UI animations."""

import math
import time

clock = getattr(time, "perf_counter", None) or getattr(time, "clock", time.time)
SAMPLE_INTERVAL = 1.0 / 120.0
MIN_ISLAND_SIZE = 25.0

# Locally tuned response/damping pairs, NOT Apple's Dynamic Island constants.
# Separate opening, closing and conversion motion, inspired by DynamicNotchKit.
SPRING_PRESETS = {
    "expand": (0.44, 0.80),
    "collapse": (0.40, 1.0),
    "resize": (0.36, 0.90),
}


def transition_preset(start, target):
    if all(end >= value for value, end in zip(start, target)) and start != target:
        return "expand"
    if all(end <= value for value, end in zip(start, target)) and start != target:
        return "collapse"
    return "resize"


def step_spring(position, velocity, target, response, damping, elapsed):
    frequency = 2.0 * math.pi / response
    displacement = position - target
    decay = math.exp(-damping * frequency * elapsed)
    if damping == 1.0:
        coefficient = velocity + frequency * displacement
        offset = (displacement + coefficient * elapsed) * decay
        speed = (velocity - frequency * coefficient * elapsed) * decay
    else:
        damped = frequency * math.sqrt(1.0 - damping * damping)
        cosine = math.cos(damped * elapsed)
        sine = math.sin(damped * elapsed)
        offset = decay * (displacement * cosine +
                          (velocity + damping * frequency * displacement) / damped * sine)
        speed = decay * (velocity * cosine -
                         (damping * frequency * velocity +
                          frequency * frequency * displacement) / damped * sine)
    return target + offset, speed


def spring_frames(size, velocity, target, response, damping):
    frames = [(list(size), list(velocity))]
    for frame in range(240):
        position = []
        speed = []
        for axis in range(2):
            value, derivative = step_spring(
                frames[-1][0][axis], frames[-1][1][axis], target[axis],
                response, damping[axis], SAMPLE_INTERVAL)
            if value < MIN_ISLAND_SIZE:
                value, derivative = MIN_ISLAND_SIZE, max(0.0, derivative)
            position.append(value)
            speed.append(derivative)
        if (max(abs(value - end) for value, end in zip(position, target)) < 0.05
                and max(abs(value) for value in speed) < 0.5):
            break
        frames.append((position, speed))
    frames.append((list(target), [0.0, 0.0]))
    return frames
