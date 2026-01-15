module fifo(
    input clk,
    input rst,
    input [7:0] data_in,
    output [7:0] data_out
);
    // Implementation here...
endmodule

module top(
    input clk,
    input rst,
    input [7:0] din,
    output [7:0] dout
);
    fifo my_fifo(
        .clk(clk),
        .rst(rst),
        .data_in(din),    // FIXED: Correct port name
        .data_out(dout)   // FIXED: Correct port name
    );
endmodule
