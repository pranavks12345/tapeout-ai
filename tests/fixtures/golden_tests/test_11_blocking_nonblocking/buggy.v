module shift_register(
    input clk,
    input [7:0] data_in,
    output reg [7:0] q1, q2, q3
);
    always @(posedge clk) begin
        q1 = data_in;    // ERROR: Should use <= not =
        q2 = q1;         // ERROR: Creates combinational loop
        q3 = q2;
    end
endmodule
