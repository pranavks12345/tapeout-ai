module combinational_logic(
    input [7:0] a, b, c,
    output reg [7:0] result
);
    always @(a) begin              // ERROR: Missing b and c in sensitivity list
        result = a + b + c;
    end
endmodule
