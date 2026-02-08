module shift_register(
    input clk,
    input [7:0] data_in,
    output reg [7:0] q1, q2, q3
);
    always @(posedge clk) begin
        q1 <= data_in;   // FIXED: Non-blocking for sequential
        q2 <= q1;
        q3 <= q2;
    end
endmodule
