// Side-by-side simulation of pcpi_mul_gold (original) and pcpi_mul_gate
// (mutated: 3'b000 and 3'b001 swap in the case decode).
// Drives a proper resetn sequence and feeds three deterministic MUL/MULH
// instructions with multiplicands chosen so that low and high halves of
// the 64-bit product differ.

`timescale 1ns/1ps

module tb_mul_compare;
    reg         clk;
    reg         resetn;
    reg         pcpi_valid;
    reg  [31:0] pcpi_insn;
    reg  [31:0] pcpi_rs1;
    reg  [31:0] pcpi_rs2;

    wire        gold_pcpi_wr,    gate_pcpi_wr;
    wire [31:0] gold_pcpi_rd,    gate_pcpi_rd;
    wire        gold_pcpi_wait,  gate_pcpi_wait;
    wire        gold_pcpi_ready, gate_pcpi_ready;

    pcpi_mul_gold u_gold (
        .clk(clk), .resetn(resetn),
        .pcpi_valid(pcpi_valid), .pcpi_insn(pcpi_insn),
        .pcpi_rs1(pcpi_rs1), .pcpi_rs2(pcpi_rs2),
        .pcpi_wr(gold_pcpi_wr), .pcpi_rd(gold_pcpi_rd),
        .pcpi_wait(gold_pcpi_wait), .pcpi_ready(gold_pcpi_ready)
    );

    pcpi_mul_gate u_gate (
        .clk(clk), .resetn(resetn),
        .pcpi_valid(pcpi_valid), .pcpi_insn(pcpi_insn),
        .pcpi_rs1(pcpi_rs1), .pcpi_rs2(pcpi_rs2),
        .pcpi_wr(gate_pcpi_wr), .pcpi_rd(gate_pcpi_rd),
        .pcpi_wait(gate_pcpi_wait), .pcpi_ready(gate_pcpi_ready)
    );

    // 100 MHz clock
    always #5 clk = ~clk;

    // RISC-V opcode 0110011, funct7=0000001, funct3 selects MUL/MULH/etc.
    // funct3 = 3'b000 = MUL   (low 32 bits)
    // funct3 = 3'b001 = MULH  (high 32 bits, signed*signed)
    function [31:0] mk_insn(input [2:0] funct3);
        mk_insn = {7'b0000001, 5'd0, 5'd0, funct3, 5'd0, 7'b0110011};
    endfunction

    integer differences;
    integer cycle;
    integer instr_i;

    // Track each fire of pcpi_ready and compare pcpi_rd at that moment.
    task issue_instr(input [31:0] insn, input [31:0] a, input [31:0] b,
                     input [127:0] label);
        integer wait_cycles;
        begin
            wait_cycles = 0;
            pcpi_valid = 1;
            pcpi_insn  = insn;
            pcpi_rs1   = a;
            pcpi_rs2   = b;
            // wait until BOTH report ready (or 80 cycles)
            while (!(gold_pcpi_ready || gate_pcpi_ready) && wait_cycles < 80) begin
                @(posedge clk);
                wait_cycles = wait_cycles + 1;
            end
            // Capture the moment exactly when either fires.
            $display("[%0s] cycle=%0d  gold_ready=%b gate_ready=%b  gold_pcpi_rd=%h  gate_pcpi_rd=%h", label, cycle + wait_cycles, gold_pcpi_ready, gate_pcpi_ready, gold_pcpi_rd, gate_pcpi_rd);
            if (gold_pcpi_rd !== gate_pcpi_rd
                || gold_pcpi_ready !== gate_pcpi_ready
                || gold_pcpi_wr !== gate_pcpi_wr)
                differences = differences + 1;
            cycle = cycle + wait_cycles;
            @(posedge clk);
            pcpi_valid = 0;
            pcpi_insn  = 0;
            pcpi_rs1   = 0;
            pcpi_rs2   = 0;
            // small idle
            repeat (3) @(posedge clk);
            cycle = cycle + 4;
        end
    endtask

    initial begin
        $dumpfile("runs/b9_fec_soundness_audit/logs/02_tb_mul_compare.vcd");
        $dumpvars(0, tb_mul_compare);

        clk         = 0;
        resetn      = 0;
        pcpi_valid  = 0;
        pcpi_insn   = 0;
        pcpi_rs1    = 0;
        pcpi_rs2    = 0;
        differences = 0;
        cycle       = 0;

        // Hold reset for 4 cycles.
        repeat (4) @(posedge clk);
        cycle = 4;
        resetn = 1;
        @(posedge clk);
        cycle = cycle + 1;

        // Instruction 1: MUL  rs1=1   rs2=1     → product = 1
        //   low  half = 1, high half = 0 → gold and gate differ.
        issue_instr(mk_insn(3'b000), 32'd1, 32'd1, "MUL  1x1");

        // Instruction 2: MUL  rs1=0x10000 rs2=0x10000 → product=0x1_0000_0000
        //   low  half = 0, high half = 1
        issue_instr(mk_insn(3'b000), 32'h0001_0000, 32'h0001_0000, "MUL  64K^2");

        // Instruction 3: MULH rs1=0x10000 rs2=0x10000 → same product
        //   high half = 1, low half = 0
        issue_instr(mk_insn(3'b001), 32'h0001_0000, 32'h0001_0000, "MULH 64K^2");

        $display("");
        $display("================================================================");
        $display("TOTAL OBSERVED DIFFERENCES BETWEEN GOLD AND GATE: %0d",
                 differences);
        $display("================================================================");
        if (differences == 0)
            $display("VERDICT: mutation NOT observable (would invalidate B9)");
        else
            $display("VERDICT: mutation IS behavior-changing — false-safe is real");
        $finish;
    end
endmodule
