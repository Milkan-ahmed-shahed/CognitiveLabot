# Cognitive Labot: A Netlist-Driven Autonomous Pipeline for Robotic Breadboard Circuit Assembly

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Hardware: STM32F103](https://img.shields.io/badge/Hardware-STM32F103-blue.svg)](https://www.st.com/en/microcontrollers-microprocessors/stm32f103.html)

Official implementation of the paper:  
**"Cognitive Labot: A Netlist-Driven Autonomous Pipeline for Robotic Breadboard Circuit Assembly"**  
*Md. Milkan Ahmed Shahed, Md. Julkar Naim Antor, Md. Sadakat Rahman Suharto, Sadia Islam Nupur, and Prof. S. M. Lutful Kabir.*  
Department of Electrical and Electronic Engineering, United International University, Dhaka, Bangladesh.

---

## 🎯 Mission & Educational Goal

The core mission of **Cognitive Labot** is to **democratize hands-on engineering education** and bridge the digital divide for students in remote, rural, and resource-constrained areas.

In many institutions around the world, students lack access to physical electronics laboratories, specialized breadboards, and precision test equipment due to high costs and geographic barriers. While circuit simulators (e.g., SPICE) provide basic theoretical familiarity, they cannot replace the critical practical learning gained from interacting with real physical components, dealing with real-world tolerances, and diagnosing physical hardware faults. Traditional remote laboratories only offer fixed, pre-wired relay matrices that restrict experimentation to rigid, predetermined configurations.

**Cognitive Labot transforms remote engineering education** by offering a fully autonomous, low-cost (~USD 365 BOM) robotic pipeline:
* **True Hands-On Remote Access:** Students in remote institutions can design arbitrary schematics in KiCad or directly through the web canvas editor from their browser.
* **Autonomous Physical Construction:** The robotic gantry automatically picks discrete passive components from calibrated trays, places them onto a magnetic breadboard, and completes physical circuit assembly in real time.
* **Live In-Situ Characterization:** Autonomous multimeter probes engage circuit nodes to take genuine electrical measurements and stream real-world readings back to the student.
* **Affordable & Replicable:** Built using accessible off-the-shelf components (NEMA 17 steppers, STM32F103, 3D-printed chassis, and a Raspberry Pi), empowering under-resourced schools to deploy state-of-the-art laboratory facilities at a fraction of commercial costs.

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
│   ├── run_experiment_1_parser.py             # Parser scaling across file length (Sec. XII-A, Table III)
│   ├── run_experiment_2_fault_detection.py    # 40-circuit fault classification benchmark (Sec. XII-B, Table IV)
│   ├── run_experiment_3_topology_recognition.py # 500-iteration topology recognition (Sec. XII-B, Table V)
│   ├── run_experiment_5.py                    # Layout planner quadratic scaling (Sec. XII-C, Table VI)
│   ├── test_planner_aborts.py                 # Spatial-validation gate abort tests (Sec. VIII-B)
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

* **Experiment 1 (Parser Scaling $\mathcal{O}(L)$, Table III):**
  ```bash
  python benchmarks/run_experiment_1_parser.py
  ```
* **Experiment 2 (Fault Classification Accuracy, Table IV):**
  ```bash
  python benchmarks/run_experiment_2_fault_detection.py
  ```
* **Experiment 3 (Topology Recognition Invariance, Table V):**
  ```bash
  python benchmarks/run_experiment_3_topology_recognition.py
  ```
* **Experiment 5 (Layout Planner Scaling, Table VI):**
  ```bash
  python benchmarks/run_experiment_5.py
  ```
* **Spatial Validation Gate Abort Tests (Section VIII-B):**
  ```bash
  python benchmarks/test_planner_aborts.py
  ```

> *Note:* Section XII-D (Table VII / Table VIII) reports physical hardware placement and insertion reliability evaluated live on the Cartesian robotic gantry testbed.

### 3. Firmware Compilation (STM32F103)
Open `firmware/stm32f103/` in **STM32CubeIDE**, build the project (`Release` configuration), and flash the `.bin` or `.hex` to the STM32F103 board via ST-Link.

---

## 📜 Citation

If you use this codebase or refer to Cognitive Labot in your research, please cite:

```bibtex
@article{shahed2026cognitivelabot,
  author={Shahed, Md. Milkan Ahmed and Antor, Md. Julkar Naim and Suharto, Md. Sadakat Rahman and Nupur, Sadia Islam and Kabir, S. M. Lutful},
  title={Cognitive Labot: A Netlist-Driven Autonomous Pipeline for Robotic Breadboard Circuit Assembly},
  journal={IEEE Access},
  year={2026}
}
```

---

## 📄 License
This project is licensed under the [MIT License](LICENSE).
