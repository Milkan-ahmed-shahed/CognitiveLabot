# Cognitive Labot: A Netlist-Driven Autonomous Pipeline for Robotic Breadboard Circuit Assembly

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Hardware: STM32F103](https://img.shields.io/badge/Hardware-STM32F103-blue.svg)](https://www.st.com/en/microcontrollers-microprocessors/stm32f103.html)

Official implementation of the paper:  
**"Cognitive Labot: A Netlist-Driven Autonomous Pipeline for Robotic Breadboard Circuit Assembly"**  
*Md. Milkan Ahmed Shahed, Md. Julkar Naim Antor, Md. Sadakat Rahman Suharto, Sadia Islam Nupur, and Siddique Md. Lutful Kabir.*  
Department of Electrical and Electronic Engineering, United International University, Dhaka, Bangladesh.

---

## 📌 System Overview

Cognitive Labot is a low-cost autonomous robotic system that translates a digital circuit schematic into a physically assembled and electrically characterized breadboard circuit. The platform executes a six-stage pipeline:
1. **KiCad Netlist Parser:** Converts S-expression netlists into labeled bipartite graphs $G = (C \cup N, E)$ in $\mathcal{O}(L)$ time.
2. **Circuit Reasoner:** Graph-based fault detection (open circuits, self-shorts, floating pins) and series-parallel graph reduction for topology identification.
3. **Inventory-Aware Synthesizer:** Automatic pairwise search for equivalent series/parallel component replacements from available tray inventory.
4. **Constraint-Aware Layout Planner:** Net-walking traversal onto physical coordinates with built-in source-safety rules.
5. **Staged Safety Validation Gate:** Six-stage logical check gating all hardware motion prior to execution.
6. **Cartesian Motion Controller:** Bare-metal STM32F103 firmware executing hardware-timer-synchronized Bresenham diagonal interpolation with trapezoidal velocity profiling and glitch-free PWM gating.

---

## 📂 Repository Structure

```
CognitiveLabot/
├── host/                    # Raspberry Pi Python reasoning and control stack
│   ├── app.py               # Flask web server entry point
│   ├── routes.py            # API routes (/upload, /apply_designer_plan, /build, /clear_board)
│   ├── templates.py         # HTML5 canvas schematic editor & control UI
│   ├── netlist_parser.py    # KiCad S-expression parser
│   ├── circuit_analyzer.py  # Graph-based fault analyzer & reduction engine
│   ├── cognitive_synthesizer.py # Live inventory pairwise equivalent search
│   ├── layout_planner.py    # Net-walking breadboard layout planner
│   ├── robot_controller.py  # High-level orchestration & LIFO board clearing
│   ├── cnc_control.py       # Serial CNC interface (USB-CDC)
│   ├── tts_controller.py    # Voice synthesis alerts (gTTS)
│   ├── mapping.json         # Calibrated (x, y, z) slot coordinate lookup
│   └── circuit_library.json # Standard topology pattern library
├── firmware/
│   └── stm32f103/           # Bare-metal STM32 CubeIDE firmware project
│       ├── Core/            # Main application, TIM2/TIM3 interrupt handlers
│       ├── Drivers/         # STM32 HAL & CMSIS drivers
│       ├── USB_DEVICE/      # USB-CDC Virtual COM Port driver
│       └── STM32F103C8TX_FLASH.ld # Linker script
├── benchmarks/              # Empirical evaluation test harnesses
│   ├── run_experiment_1_parser.py             # Parser scaling across file length (Table 2)
│   ├── run_experiment_2_fault_detection.py    # 40-circuit fault classification benchmark (Table 3)
│   ├── run_experiment_3_topology_recognition.py # 500-iteration topology recognition (Table 4)
│   ├── run_experiment_5.py                    # Layout planner quadratic scaling (Table 5)
│   └── bench_provenance.py                    # Host CPU & platform provenance logger
├── requirements.txt         # Python dependencies
├── LICENSE                  # MIT License
└── README.md
```

---

## 🚀 Quick Start

### 1. Host Software Setup (Raspberry Pi / Workstation)
Clone the repository and install dependencies:
```bash
git clone https://github.com/Milkan-ahmed-shahed/CognitiveLabot.git
cd CognitiveLabot
pip install -r requirements.txt
```

Run the web dashboard:
```bash
cd host
python app.py
```
Access the interactive web UI at `http://localhost:5000`.

### 2. Reproducing Paper Experimental Benchmarks
The verification experiments reported in Section XII can be executed directly from the `benchmarks/` directory:

* **Experiment 1 (Parser Scaling $\mathcal{O}(L)$):**
  ```bash
  python benchmarks/run_experiment_1_parser.py
  ```
* **Experiment 2 (Fault Classification Accuracy):**
  ```bash
  python benchmarks/run_experiment_2_fault_detection.py
  ```
* **Experiment 3 (Topology Recognition Invariance):**
  ```bash
  python benchmarks/run_experiment_3_topology_recognition.py
  ```
* **Experiment 5 (Layout Planner Scaling):**
  ```bash
  python benchmarks/run_experiment_5.py
  ```

### 3. Firmware Compilation (STM32F103)
Open `firmware/stm32f103/` in **STM32CubeIDE**, build the project (`Release` configuration), and flash the `.bin` or `.hex` to the STM32F103 board via ST-Link.

---

## 📜 Citation

If you use this codebase or refer to Cognitive Labot in your research, please cite:

```bibtex
@article{shahed2026cognitivelabot,
  author={Shahed, Md. Milkan Ahmed and Antor, Md. Julkar Naim and Suharto, Md. Sadakat Rahman and Nupur, Sadia Islam and Kabir, Siddique Md. Lutful},
  title={Cognitive Labot: A Netlist-Driven Autonomous Pipeline for Robotic Breadboard Circuit Assembly},
  journal={IEEE Access},
  year={2026}
}
```

---

## 📄 License
This project is licensed under the [MIT License](LICENSE).
