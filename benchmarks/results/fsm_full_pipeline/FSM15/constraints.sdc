# TapeOut AI Generated SDC (from user constraints)
# Target: 100.0 MHz (10.000 ns period)

create_clock -name clk -period 10.000 [get_ports {clk}]
set_clock_uncertainty 1.000 [get_clocks clk]
set_input_delay -clock clk 2.000 [all_inputs]
set_output_delay -clock clk 2.000 [all_outputs]
set_false_path -from [get_ports {rst}]
set_max_fanout 100 [current_design]
set_max_transition 0.500 [current_design]
