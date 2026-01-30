module inverter(
    output a,      // Should be input
    output reg b
);
    always @(*) begin
        b = ~a;
    end
endmodule
