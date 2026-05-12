`timescale 1ns/1ps
module tb_bit_diff_fsmd_2p_4;


    bit_diff_fsmd_2p_4 dut ();

    always #5 * = ~*;

    integer test_count, pass_count, fail_count;

    initial begin
        $dumpfile("dump.vcd");
        $dumpvars(0, tb_bit_diff_fsmd_2p_4);
        test_count = 0; pass_count = 0; fail_count = 0;


        // Reset
        // No reset signal detected
        #100;
        // No reset signal detected
        #10; #10;

        // === Reset verification ===
        test_count = test_count + 1;

        // === Input edge cases ===

        // === FSM 'state_r': 3 states, 3 transitions ===
        // --- FSM traversal 1 ---
        repeat(6) #10;
        repeat(5) #10;
        // --- FSM traversal 2 ---
        repeat(6) #10;
        repeat(5) #10;
        // --- FSM traversal 3 ---
        repeat(6) #10;
        repeat(5) #10;
        // --- FSM traversal 4 ---
        repeat(6) #10;
        repeat(5) #10;
        // --- Edge: max values ---
        repeat(15) #10;
        repeat(10) #10;
        // --- Edge: zero values ---
        repeat(15) #10;
        repeat(10) #10;
        // --- Alternating patterns ---
        repeat(4) #10;
        repeat(4) #10;
        repeat(4) #10;
        repeat(4) #10;
        repeat(4) #10;
        repeat(4) #10;
        repeat(4) #10;
        repeat(4) #10;

        // === Final output check ===
        repeat(20) #10;
        test_count = test_count + 1;

        $display("PASS: %0d  FAIL: %0d", pass_count, fail_count);
        $finish;
    end
endmodule
