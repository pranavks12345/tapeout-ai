module c01_logic (
    input  logic       clk,
    input  logic [7:0] a,
    input  logic [7:0] b,
    output logic [7:0] y
);
    logic [7:0] tmp;
    always_ff @(posedge clk) tmp <= a + b;
    assign y = tmp;
endmodule
