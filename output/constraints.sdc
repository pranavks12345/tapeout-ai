# RTL-Autopilot Generated SDC
# Target: 100.0 MHz (10.000 ns period)

# Clock definition
create_clock -name clk -period 10.000 [get_ports {clk}]

# Clock uncertainty (10% of period for pre-layout)
set_clock_uncertainty 1.000 [get_clocks clk]

# Input/output delays (20% of period)
set_input_delay -clock clk 2.000 [all_inputs]
set_output_delay -clock clk 2.000 [all_outputs]

# Don't time reset
set_false_path -from [get_ports {rst}]

# Max fanout
set_max_fanout 100 [current_design]

# Max transition (10% of period, clamped to 0.5ns)
set_max_transition 0.500 [current_design]
