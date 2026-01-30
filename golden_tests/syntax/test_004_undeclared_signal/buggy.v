module logic_block(
    input a, b,
    output reg out
);
    always @(*) begin
        out = temp & b;  // 'temp' not declared
    end
endmodule
