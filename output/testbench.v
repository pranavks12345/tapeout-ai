`timescale 1ns/1ps

module tb_motor_controller;

    // Clock and reset
    reg clk;
    reg rst_n;
    
    // Inputs
    reg [7:0] target_speed;
    reg [7:0] sensor_speed;
    reg enable;
    reg fault_clear;
    
    // Outputs
    wire [7:0] pwm_duty;
    wire pwm_out;
    wire fault;
    wire [2:0] status;
    
    // Test variables
    integer test_count;
    integer pass_count;
    integer fail_count;
    integer i;
    
    // Expected values
    reg [2:0] expected_state;
    reg expected_fault;
    
    // DUT instantiation
    motor_controller dut (
        .clk(clk),
        .rst_n(rst_n),
        .target_speed(target_speed),
        .sensor_speed(sensor_speed),
        .enable(enable),
        .fault_clear(fault_clear),
        .pwm_duty(pwm_duty),
        .pwm_out(pwm_out),
        .fault(fault),
        .status(status)
    );
    
    // Clock generation
    initial begin
        clk = 0;
        forever #5 clk = ~clk;
    end
    
    // VCD dump
    initial begin
        $dumpfile("dump.vcd");
        $dumpvars(0, tb_motor_controller);
    end
    
    // Test checking task
    task check_result;
        input [2:0] exp_state;
        input exp_fault_val;
        input [255:0] test_name;
        begin
            test_count = test_count + 1;
            $display("STATE: %0d", dut.state);
            if (dut.state === exp_state && fault === exp_fault_val) begin
                $display("PASS: %0s - State=%0d, Fault=%0b", test_name, dut.state, fault);
                pass_count = pass_count + 1;
            end else begin
                $display("FAIL: %0s - Expected State=%0d, Got=%0d, Expected Fault=%0b, Got=%0b", 
                        test_name, exp_state, dut.state, exp_fault_val, fault);
                fail_count = fail_count + 1;
            end
        end
    endtask
    
    // Wait task
    task wait_cycles;
        input integer cycles;
        begin
            repeat(cycles) @(posedge clk);
        end
    endtask
    
    // Reset task
    task apply_reset;
        begin
            rst_n = 0;
            #100;
            rst_n = 1;
            #10;
        end
    endtask
    
    // Initialize inputs task
    task init_inputs;
        begin
            target_speed = 8'h00;
            sensor_speed = 8'h00;
            enable = 1'b0;
            fault_clear = 1'b0;
        end
    endtask
    
    // Test IDLE state
    task test_idle_state;
        begin
            $display("\n=== Testing IDLE State ===");
            init_inputs();
            enable = 1'b0;
            wait_cycles(5);
            check_result(3'b000, 1'b0, "IDLE State Test");
        end
    endtask
    
    // Test STARTUP state
    task test_startup_state;
        begin
            $display("\n=== Testing STARTUP State ===");
            init_inputs();
            target_speed = 8'h50;
            sensor_speed = 8'h00;
            enable = 1'b1;
            wait_cycles(10);
            check_result(3'b001, 1'b0, "STARTUP State Test");
        end
    endtask
    
    // Test RUNNING state
    task test_running_state;
        begin
            $display("\n=== Testing RUNNING State ===");
            target_speed = 8'h80;
            sensor_speed = 8'h7F;
            enable = 1'b1;
            wait_cycles(50);
            check_result(3'b010, 1'b0, "RUNNING State Test");
        end
    endtask
    
    // Test BRAKING state
    task test_braking_state;
        begin
            $display("\n=== Testing BRAKING State ===");
            target_speed = 8'h00;
            sensor_speed = 8'h60;
            enable = 1'b0;
            wait_cycles(20);
            check_result(3'b011, 1'b0, "BRAKING State Test");
        end
    endtask
    
    // Test FAULT state
    task test_fault_state;
        begin
            $display("\n=== Testing FAULT State ===");
            target_speed = 8'hFF;
            sensor_speed = 8'h00;
            enable = 1'b1;
            wait_cycles(30);
            check_result(3'b100, 1'b1, "FAULT State Test");
        end
    endtask
    
    // Test COOLDOWN state
    task test_cooldown_state;
        begin
            $display("\n=== Testing COOLDOWN State ===");
            fault_clear = 1'b1;
            wait_cycles(10);
            fault_clear = 1'b0;
            wait_cycles(20);
            check_result(3'b101, 1'b0, "COOLDOWN State Test");
        end
    endtask
    
    // Test edge cases
    task test_edge_cases;
        begin
            $display("\n=== Testing Edge Cases ===");
            
            // Test 1: Maximum target speed
            init_inputs();
            target_speed = 8'hFF;
            sensor_speed = 8'h00;
            enable = 1'b1;
            wait_cycles(10);
            check_result(3'b001, 1'b0, "Max Target Speed");
            
            // Test 2: Zero target speed
            target_speed = 8'h00;
            sensor_speed = 8'h50;
            wait_cycles(10);
            check_result(3'b011, 1'b0, "Zero Target Speed");
            
            // Test 3: Equal speeds
            target_speed = 8'h80;
            sensor_speed = 8'h80;
            enable = 1'b1;
            wait_cycles(20);
            check_result(3'b010, 1'b0, "Equal Speeds");
            
            // Test 4: Mid-range values
            target_speed = 8'h7F;
            sensor_speed = 8'h40;
            wait_cycles(15);
            check_result(3'b010, 1'b0, "Mid-range Values");
        end
    endtask
    
    // Test state transitions
    task test_state_transitions;
        begin
            $display("\n=== Testing State Transitions ===");
            
            // IDLE to STARTUP
            init_inputs();
            wait_cycles(5);
            enable = 1'b1;
            target_speed = 8'h60;
            wait_cycles(5);
            check_result(3'b001, 1'b0, "IDLE to STARTUP Transition");
            
            // STARTUP to RUNNING
            sensor_speed = 8'h5F;
            wait_cycles(30);
            check_result(3'b010, 1'b0, "STARTUP to RUNNING Transition");
            
            // RUNNING to BRAKING
            enable = 1'b0;
            wait_cycles(10);
            check_result(3'b011, 1'b0, "RUNNING to BRAKING Transition");
            
            // BRAKING to IDLE
            sensor_speed = 8'h00;
            wait_cycles(15);
            check_result(3'b000, 1'b0, "BRAKING to IDLE Transition");
        end
    endtask
    
    // Test PWM functionality
    task test_pwm_functionality;
        begin
            $display("\n=== Testing PWM Functionality ===");
            init_inputs();
            target_speed = 8'h40;
            sensor_speed = 8'h00;
            enable = 1'b1;
            wait_cycles(20);
            
            if (pwm_duty > 8'h00) begin
                $display("PASS: PWM Duty Cycle Active - Value=%0d", pwm_duty);
                pass_count = pass_count + 1;
            end else begin
                $display("FAIL: PWM Duty Cycle Not Active");
                fail_count = fail_count + 1;
            end
            test_count = test_count + 1;
        end
    endtask
    
    // Main test sequence
    initial begin
        // Initialize
        test_count = 0;
        pass_count = 0;
        fail_count = 0;
        
        $display("Starting Motor Controller Testbench");
        
        // Apply reset
        apply_reset();
        
        // Run all tests
        test_idle_state();
        test_startup_state();
        test_running_state();
        test_braking_state();
        test_fault_state();
        test_cooldown_state();
        test_edge_cases();
        test_state_transitions();
        test_pwm_functionality();
        
        // Additional comprehensive test
        $display("\n=== Comprehensive State Coverage Test ===");
        apply_reset();
        
        // Force through all states systematically
        for (i = 0; i < 6; i = i + 1) begin
            case (i)
                0: begin
                    init_inputs();
                    wait_cycles(5);
                    $display("STATE: %0d", dut.state);
                end
                1: begin
                    enable = 1'b1;
                    target_speed = 8'h30;
                    wait_cycles(10);
                    $display("STATE: %0d", dut.state);
                end
                2: begin
                    sensor_speed = 8'h2F;
                    wait_cycles(20);
                    $display("STATE: %0d", dut.state);
                end
                3: begin
                    enable = 1'b0;
                    wait_cycles(10);
                    $display("STATE: %0d", dut.state);
                end
                4: begin
                    target_speed = 8'hFF;
                    sensor_speed = 8'h00;
                    enable = 1'b1;
                    wait_cycles(25);
                    $display("STATE: %0d", dut.state);
                end
                5: begin
                    fault_clear = 1'b1;
                    wait_cycles(5);
                    fault_clear = 1'b0;
                    wait_cycles(15);
                    $display("STATE: %0d", dut.state);
                end
            endcase
        end
        
        // Final summary
        $display("\n=== Test Summary ===");
        $display("PASS: %0d  FAIL: %0d", pass_count, fail_count);
        $display("Total Tests: %0d", test_count);
        
        if (fail_count == 0) begin
            $display("ALL TESTS PASSED!");
        end else begin
            $display("SOME TESTS FAILED!");
        end
        
        #100;
        $finish;
    end

endmodule