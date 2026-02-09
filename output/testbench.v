`timescale 1ns/1ps

module tb_simple_counter;
    // Testbench signals
    reg clk;
    reg rst;
    wire [7:0] count;
    
    // Test tracking variables
    integer test_count;
    integer pass_count;
    integer fail_count;
    
    // Expected value tracking
    reg [7:0] expected_count;
    
    // DUT instantiation
    simple_counter dut(
        .clk(clk),
        .rst(rst),
        .count(count)
    );
    
    // Clock generation
    always #5 clk = ~clk;
    
    // VCD dump
    initial begin
        $dumpfile("dump.vcd");
        $dumpvars(0, tb_simple_counter);
    end
    
    // Task to check results
    task check_result;
        input [7:0] expected;
        input [255:0] test_name;
        begin
            test_count = test_count + 1;
            if (count === expected) begin
                pass_count = pass_count + 1;
                $display("PASS: %s - Expected: %d, Got: %d", test_name, expected, count);
            end else begin
                fail_count = fail_count + 1;
                $display("FAIL: %s - Expected: %d, Got: %d", test_name, expected, count);
            end
        end
    endtask
    
    // Task to wait for clock edges and update expected value
    task wait_clk_and_increment;
        begin
            @(posedge clk);
            #1; // Small delay for signal propagation
            if (!rst)
                expected_count = expected_count + 1;
        end
    endtask
    
    // Task to apply reset
    task apply_reset;
        begin
            rst = 1'b1;
            expected_count = 8'b0;
            @(posedge clk);
            #1;
            rst = 1'b0;
        end
    endtask
    
    // Main test sequence
    initial begin
        // Initialize
        clk = 1'b0;
        rst = 1'b0;
        test_count = 0;
        pass_count = 0;
        fail_count = 0;
        expected_count = 8'b0;
        
        // Test 1: Initial reset sequence
        rst = 1'b1;
        #100;
        @(posedge clk);
        #1;
        check_result(8'b0, "Initial Reset");
        rst = 1'b0;
        
        // Test 2: First increment after reset
        wait_clk_and_increment();
        check_result(8'd1, "First Increment");
        
        // Test 3: Second increment
        wait_clk_and_increment();
        check_result(8'd2, "Second Increment");
        
        // Test 4: Multiple increments to reach mid-range value
        repeat(125) begin
            wait_clk_and_increment();
        end
        check_result(8'd127, "Mid-range Value (127)");
        
        // Test 5: Continue to 128 (MSB set)
        wait_clk_and_increment();
        check_result(8'd128, "MSB Set (128)");
        
        // Test 6: Reset during counting
        apply_reset();
        check_result(8'd0, "Reset During Counting");
        
        // Test 7: Count to 254 (near maximum)
        repeat(254) begin
            wait_clk_and_increment();
        end
        check_result(8'd254, "Near Maximum (254)");
        
        // Test 8: Count to maximum value (255)
        wait_clk_and_increment();
        check_result(8'd255, "Maximum Value (255)");
        
        // Test 9: Overflow from 255 to 0
        wait_clk_and_increment();
        check_result(8'd0, "Overflow to Zero");
        
        // Test 10: Count after overflow
        wait_clk_and_increment();
        check_result(8'd1, "Count After Overflow");
        
        // Test 11: Multiple resets
        apply_reset();
        check_result(8'd0, "First Reset in Sequence");
        
        wait_clk_and_increment();
        wait_clk_and_increment();
        apply_reset();
        check_result(8'd0, "Second Reset in Sequence");
        
        // Test 12: Final counting sequence
        repeat(10) begin
            wait_clk_and_increment();
        end
        check_result(8'd10, "Final Count Test");
        
        // Test summary
        $display("\n=== TEST SUMMARY ===");
        $display("PASS: %0d  FAIL: %0d", pass_count, fail_count);
        $display("Total Tests: %0d", test_count);
        
        if (fail_count == 0)
            $display("ALL TESTS PASSED!");
        else
            $display("SOME TESTS FAILED!");
            
        $finish;
    end
    
endmodule