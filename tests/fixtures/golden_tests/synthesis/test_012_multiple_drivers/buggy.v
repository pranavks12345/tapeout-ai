module conflict(
    input a, b,
    output reg out
);
    always @(*) begin
        out = a;
    end
    
    always @(*) begin
        out = b;  // Multiple drivers for 'out'
    end
endmodule
