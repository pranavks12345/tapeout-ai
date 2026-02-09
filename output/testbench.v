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
        
        // Test 4: Count to 10
        repeat(8) begin
            wait_clk_and_increment();
        end
        check_result(8'd10, "Count to 10");
        
        // Test 5: Reset during counting
        apply_reset();
        check_result(8'd0, "Reset During Count");
        
        // Test 6: Count to mid-range value (127)
        repeat(127) begin
            wait_clk_and_increment();
        end
        check_result(8'd127, "Count to Mid-Range (127)");
        
        // Test 7: Count to 254 (near max)
        repeat(127) begin
            wait_clk_and_increment();
        end
        check_result(8'd254, "Count to Near Max (254)");
        
        // Test 8: Count to 255 (max value)
        wait_clk_and_increment();
        check_result(8'd255, "Count to Max (255)");
        
        // Test 9: Overflow from 255 to 0
        wait_clk_and_increment();
        expected_count = 8'd0; // Handle overflow
        check_result(8'd0, "Overflow to 0");
        
        // Test 10: Count after overflow
        wait_clk_and_increment();
        check_result(8'd1, "Count After Overflow");
        
        // Test 11: Multiple resets
        apply_reset();
        check_result(8'd0, "Multiple Reset 1");
        wait_clk_and_increment();
        check_result(8'd1, "After Multiple Reset 1");
        apply_reset();
        check_result(8'd0, "Multiple Reset 2");
        
        // Test 12: Reset timing test - reset asserted for multiple cycles
        rst = 1'b1;
        repeat(5) @(posedge clk);
        #1;
        check_result(8'd0, "Reset Held Multiple Cycles");
        rst = 1'b0;
        
        // Test 13: Final counting test
        repeat(50) begin
            wait_clk_and_increment();
        end
        check_result(8'd50, "Final Count Test");
        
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