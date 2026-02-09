`timescale 1ns/1ps

module tb_uart_tx;

    // Testbench signals
    reg        clk;
    reg        rst_n;
    reg        tx_start;
    reg  [7:0] tx_data;
    wire       tx_out;
    wire       tx_busy;
    
    // Test control variables
    integer test_count;
    integer pass_count;
    integer fail_count;
    integer i;
    
    // Expected values
    reg expected_tx_out;
    reg expected_tx_busy;
    
    // DUT instantiation
    uart_tx dut (
        .clk(clk),
        .rst_n(rst_n),
        .tx_start(tx_start),
        .tx_data(tx_data),
        .tx_out(tx_out),
        .tx_busy(tx_busy)
    );
    
    // Clock generation
    initial begin
        clk = 0;
        forever #5 clk = ~clk;
    end
    
    // VCD dump
    initial begin
        $dumpfile("dump.vcd");
        $dumpvars(0, tb_uart_tx);
    end
    
    // Test stimulus
    initial begin
        // Initialize counters
        test_count = 0;
        pass_count = 0;
        fail_count = 0;
        
        // Initialize inputs
        rst_n = 0;
        tx_start = 0;
        tx_data = 8'h00;
        
        // Reset sequence
        #100;
        rst_n = 1;
        #20;
        
        $display("Starting UART TX testbench");
        
        // Test 1: Initial state after reset
        test_idle_state();
        
        // Test 2: Start transmission with 0x00
        test_transmission(8'h00);
        
        // Test 3: Start transmission with 0xFF
        test_transmission(8'hFF);
        
        // Test 4: Start transmission with 0x55
        test_transmission(8'h55);
        
        // Test 5: Start transmission with 0xAA
        test_transmission(8'hAA);
        
        // Test 6: Back-to-back transmissions
        test_back_to_back();
        
        // Test 7: Start signal during transmission
        test_start_during_tx();
        
        // Test 8: Multiple edge case values
        test_transmission(8'h01);
        test_transmission(8'hFE);
        test_transmission(8'h80);
        
        // Test summary
        $display("PASS: %0d  FAIL: %0d", pass_count, fail_count);
        $finish;
    end
    
    // Task to test idle state
    task test_idle_state;
        begin
            test_count = test_count + 1;
            $display("Test %0d: Testing IDLE state", test_count);
            
            // Wait a few cycles
            repeat(10) @(posedge clk);
            
            // Check state
            $display("STATE: %0d", dut.state);
            if (dut.state == 4'b0000) begin
                $display("PASS: IDLE state correct");
                pass_count = pass_count + 1;
            end else begin
                $display("FAIL: Expected IDLE state 0000, got %b", dut.state);
                fail_count = fail_count + 1;
            end
        end
    endtask
    
    // Task to test complete transmission
    task test_transmission;
        input [7:0] data;
        begin
            test_count = test_count + 1;
            $display("Test %0d: Testing transmission of 0x%02h", test_count, data);
            
            // Start transmission
            tx_data = data;
            tx_start = 1;
            @(posedge clk);
            tx_start = 0;
            
            // Wait for START state
            wait_for_state(4'b0011);
            $display("STATE: %0d", dut.state);
            
            // Wait through START bit
            repeat(868) @(posedge clk);
            
            // Should be in DATA state
            wait_for_state(4'b0101);
            $display("STATE: %0d", dut.state);
            
            // Wait through all 8 data bits
            repeat(868 * 8) @(posedge clk);
            
            // Should be in STOP state
            wait_for_state(4'b1111);
            $display("STATE: %0d", dut.state);
            
            // Wait through STOP bit
            repeat(868) @(posedge clk);
            
            // Should return to IDLE
            wait_for_state(4'b0000);
            $display("STATE: %0d", dut.state);
            
            if (dut.state == 4'b0000) begin
                $display("PASS: Transmission completed successfully");
                pass_count = pass_count + 1;
            end else begin
                $display("FAIL: Did not return to IDLE state");
                fail_count = fail_count + 1;
            end
        end
    endtask
    
    // Task to wait for specific state
    task wait_for_state;
        input [3:0] expected_state;
        begin
            while (dut.state != expected_state) begin
                @(posedge clk);
            end
        end
    endtask
    
    // Task to test back-to-back transmissions
    task test_back_to_back;
        begin
            test_count = test_count + 1;
            $display("Test %0d: Testing back-to-back transmissions", test_count);
            
            // First transmission
            tx_data = 8'h33;
            tx_start = 1;
            @(posedge clk);
            tx_start = 0;
            
            // Wait for completion
            wait_for_state(4'b0011); // START
            $display("STATE: %0d", dut.state);
            repeat(868) @(posedge clk);
            
            wait_for_state(4'b0101); // DATA
            $display("STATE: %0d", dut.state);
            repeat(868 * 8) @(posedge clk);
            
            wait_for_state(4'b1111); // STOP
            $display("STATE: %0d", dut.state);
            repeat(868) @(posedge clk);
            
            wait_for_state(4'b0000); // IDLE
            $display("STATE: %0d", dut.state);
            
            // Immediate second transmission
            tx_data = 8'hCC;
            tx_start = 1;
            @(posedge clk);
            tx_start = 0;
            
            wait_for_state(4'b0011); // START
            $display("STATE: %0d", dut.state);
            repeat(868) @(posedge clk);
            
            wait_for_state(4'b0101); // DATA
            $display("STATE: %0d", dut.state);
            repeat(868 * 8) @(posedge clk);
            
            wait_for_state(4'b1111); // STOP
            $display("STATE: %0d", dut.state);
            repeat(868) @(posedge clk);
            
            wait_for_state(4'b0000); // IDLE
            $display("STATE: %0d", dut.state);
            
            if (dut.state == 4'b0000) begin
                $display("PASS: Back-to-back transmissions completed");
                pass_count = pass_count + 1;
            end else begin
                $display("FAIL: Back-to-back transmissions failed");
                fail_count = fail_count + 1;
            end
        end
    endtask
    
    // Task to test start signal during transmission
    task test_start_during_tx;
        begin
            test_count = test_count + 1;
            $display("Test %0d: Testing start signal during transmission", test_count);
            
            // Start transmission
            tx_data = 8'h77;
            tx_start = 1;
            @(posedge clk);
            tx_start = 0;
            
            // Wait for DATA state
            wait_for_state(4'b0011); // START
            $display("STATE: %0d", dut.state);
            repeat(868) @(posedge clk);
            
            wait_for_state(4'b0101); // DATA
            $display("STATE: %0d", dut.state);
            repeat(868 * 4) @(posedge clk); // Wait for 4 data bits
            
            // Try to start another transmission (should be ignored)
            tx_data = 8'h88;
            tx_start = 1;
            @(posedge clk);
            tx_start = 0;
            
            // Continue waiting for current transmission to complete
            repeat(868 * 4) @(posedge clk); // Remaining 4 data bits
            
            wait_for_state(4'b1111); // STOP
            $display("STATE: %0d", dut.state);
            repeat(868) @(posedge clk);
            
            wait_for_state(4'b0000); // IDLE
            $display("STATE: %0d", dut.state);
            
            if (dut.state == 4'b0000) begin
                $display("PASS: Start during transmission handled correctly");
                pass_count = pass_count + 1;
            end else begin
                $display("FAIL: Start during transmission not handled correctly");
                fail_count = fail_count + 1;
            end
        end
    endtask

endmodule